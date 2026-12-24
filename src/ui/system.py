"""Split from menu.py - see menu.py (shim) for the map."""
import math
import pygame
import random
from core.config import (C_GREY, C_ORANGE, C_TERMINAL, C_WHITE, HEIGHT, WIDTH, font_btn, font_prompt, font_speaker, font_terminal, font_terminal_small, font_title, get_scaled_mouse, screen)
from engine.core import LEGACY_RNG as _rng_legacy  # RPE6 R6: named 'legacy' rng stream

from core.state import STATE

from core import mission_meta as _mission_meta

from ui.widgets import ModernButton
from engine.core import now_ms as _now_ms  # RPE6 B-001 timebase
from engine.text import T as _T  # RPE6 Phase 4 text table
from ui import kit as _K

# Settings controls on the shared KRAPNET kit palette.
_IDLE_EDGE = (74, 60, 42)
_WELL = (10, 10, 11)
_HOT_BG = (40, 28, 14)


# ─────────────────────────────────────────────

# SETTINGS - CRT TERMINAL style, 6 tabs, live-apply + Apply button

# Tabs: DISPLAY · AUDIO · GAMEPLAY · GRAPHICS · CONTROLS · ACCESSIBILITY

# ─────────────────────────────────────────────

SETTINGS_RESOLUTIONS = ["1920x1080", "1600x900", "1280x720"]

DISPLAY_MODES = ["WINDOWED", "FULLSCREEN"]

SETTINGS_TABS = ["VIDEO", "AUDIO", "GAMEPLAY", "IMAGE", "CONTROLS", "ACCESS", "JUMP"]

# Curated save-safe chapter/scene jump menu (all targets map to core.dev_jumps.DEV_JUMPS).
SETTINGS_JUMP_GROUPS = (
    ("M0-M2", (
        ("m0", "FILE 00 // DEPOT 114", "Unlisted archive tape — Manifest 114"),
        ("walk", "HARBOR WALK", "Opening harbor exploration"),
        ("m1-game", "M1 WAREHOUSE", "Mission 1 playable start"),
        ("m1-safe", "M1 SAFE KEYPAD", "Notebook safe puzzle (742)"),
        ("m2", "M2 INTRO", "Mission 2 intro cutscene"),
        ("m2-game", "M2 ROUTE 12", "Mission 2 start"),
        ("m2-sniper", "M2 SNIPER 3D", "Route 12 sniper ambush"),
        ("m2-after-sniper", "M2 POST-SNIPER", "After sniper fight"),
        ("m2-flank", "M2 FLANK", "Flank phase & cutscene"),
        ("m2-truck", "M2 TRUCK", "Truck escape stage"),
    )),
    ("M3-M5", (
        ("m3-game", "M3 BREAKOUT", "Prison cell breakout"),
        ("m3-comms", "M3 COMMS WING", "Service door & comms wing"),
        ("m3-archives", "M3 ARCHIVES", "Archives wing checkpoint"),
        ("m3-kill-order", "M3 KILL ORDER", "Ground floor w/ Volkov"),
        ("m3-broadcast", "M3 BROADCAST", "Broadcast wing gauntlet"),
        ("m4-game", "M4 AFTERMATH", "Street aftermath start"),
        ("m4-station", "M4 STATION", "Radio station interior"),
        ("m4-tower", "M4 TOWER SIEGE", "Transmitter holdout"),
        ("m5-hq", "M5 GUARD HQ", "Vasile's office walk"),
        ("m5-printworks", "M5 PRINTWORKS", "MAG print works raid"),
    )),
    ("M6", (
        ("m6", "M6 INTRO", "Mission 6 intro cutscene"),
        ("m6-game", "M6 CUSTOMS", "Border customs start"),
        ("m6-crossing", "M6 CROSSING", "No-man's-land crossing"),
        ("m6-rail", "M6 RAIL YARD", "Top-down rail yard"),
        ("m6-boxcar", "M6 BOXCAR", "Volkov's boxcar talk"),
        ("m6-train", "M6 TRAIN 3D", "3D train checkpoint"),
        ("m6-3d", "M6 SHOOTOUT 3D", "3D train shootout"),
        ("m6-yard", "M6 YARD 3D", "'Who is Ucilev?' 3D yard"),
        ("m6-ending", "M6 ENDING", "Mission 6 ending film"),
        ("m6-heli", "M6 HELI FINALE", "Helicopter finale"),
    )),
    ("M7", (
        ("m7", "M7 ARRIVAL", "Fallow Ground intro film"),
        ("m7-chores", "M7 FARM CHORES", "Top-down farm chores"),
        ("m7-runner", "M7 RUNNER FILM", "Alex on the bike"),
        ("m7-prep", "M7 FARM PREP", "Pick 2 of 3 defenses"),
        ("m7-raid", "M7 RAID 3D", "3D farm raid (base)"),
        ("m7-raid-prepped", "M7 RAID PREPPED", "3D raid (all 3 preps)"),
        ("m7-raid-w2", "M7 RAID WAVE 2", "Trucks wave checkpoint"),
        ("m7-raid-w3", "M7 RAID WAVE 3", "Barn fire checkpoint"),
        ("m7-finale", "M7 FINALE FILM", "Burning-farm night film"),
        ("m7-choice", "M7 RADIO CHOICE", "Pick Revenge or Duty"),
    )),
    ("M8 REV", (
        ("m8", "M8 REVENGE", "Revenge route from start"),
        ("m8-trap", "M8 TRAP 3D", "Route 12 3D trap fight"),
        ("m8-gantry", "M8 GANTRY 3D", "3D gantry climb to Vasile"),
        ("m8-friends", "M8 CATWALK", "Catwalk beat w/ Vasile"),
        ("m8-kill", "M8 STANDOFF", "Catwalk standoff shot"),
        ("m8-chase", "M8 CHASE 3D", "3D tractor chase"),
        ("m8-heli", "M8 HELI BOSS", "Chase helicopter mini-boss"),
        ("m8-ending", "M8 CROSSING END", "Chase ending at crossing"),
        ("m8-epilogue", "M8 EPILOGUE", "Revenge epilogue films"),
        ("m8-credits", "M8 CREDITS", "End credits"),
    )),
    ("M8 DUTY", (
        ("m8-duty", "M8 DUTY START", "Head of State approach"),
        ("m8-mansion", "M8 MANSION 3D", "3D Mansion w/ Bodi & Alex"),
        ("m8-hall", "M8 GRAND HALL", "Security room checkpoint"),
        ("m8-study", "M8 STUDY DOOR", "Kick Retardovici's door"),
        ("m8-helipad", "M8 HELIPAD", "Helipad terrace holdout"),
        ("m8-liftoff", "M8 LIFTOFF FILM", "Study & heli liftoff"),
        ("m8-flight", "M8 FLIGHT 3D", "Last Flight door-gunner"),
        ("m8-flight-tail", "M8 TAIL ROTOR", "Route 12 tail-rotor"),
        ("m8-flight-ucilev", "M8 UCILEV DUEL", "Ucilev gunship duel"),
        ("m8-ridge", "M8 RIDGE 3D", "Sniper ridge finale"),
    )),
)

# Progressive unlock mapping: jump key -> (required completed mission key, short label).
# Completing a mission unlocks that mission's jumps across all slots.
JUMP_REQUIREMENTS = {
    "m0": ("MISSION1", "M1"),
    "walk": ("MISSION1", "M1"),
    "m1-game": ("MISSION1", "M1"),
    "m1-safe": ("MISSION1", "M1"),
    "m2": ("MISSION2", "M2"),
    "m2-game": ("MISSION2", "M2"),
    "m2-sniper": ("MISSION2", "M2"),
    "m2-after-sniper": ("MISSION2", "M2"),
    "m2-flank": ("MISSION2", "M2"),
    "m2-truck": ("MISSION2", "M2"),
    "m3-game": ("MISSION3", "M3"),
    "m3-comms": ("MISSION3", "M3"),
    "m3-archives": ("MISSION3", "M3"),
    "m3-kill-order": ("MISSION3", "M3"),
    "m3-broadcast": ("MISSION3", "M3"),
    "m4-game": ("MISSION4", "M4"),
    "m4-station": ("MISSION4", "M4"),
    "m4-tower": ("MISSION4", "M4"),
    "m5-hq": ("MISSION5", "M5"),
    "m5-printworks": ("MISSION5", "M5"),
    "m6": ("MISSION6", "M6"),
    "m6-game": ("MISSION6", "M6"),
    "m6-crossing": ("MISSION6", "M6"),
    "m6-rail": ("MISSION6", "M6"),
    "m6-boxcar": ("MISSION6", "M6"),
    "m6-train": ("MISSION6", "M6"),
    "m6-3d": ("MISSION6", "M6"),
    "m6-yard": ("MISSION6", "M6"),
    "m6-ending": ("MISSION6", "M6"),
    "m6-heli": ("MISSION6", "M6"),
    "m7": ("MISSION7", "M7"),
    "m7-chores": ("MISSION7", "M7"),
    "m7-runner": ("MISSION7", "M7"),
    "m7-prep": ("MISSION7", "M7"),
    "m7-raid": ("MISSION7", "M7"),
    "m7-raid-prepped": ("MISSION7", "M7"),
    "m7-raid-w2": ("MISSION7", "M7"),
    "m7-raid-w3": ("MISSION7", "M7"),
    "m7-finale": ("MISSION7", "M7"),
    "m7-choice": ("MISSION7", "M7"),
    "m8": ("MISSION8_REVENGE", "M8 REV"),
    "m8-trap": ("MISSION8_REVENGE", "M8 REV"),
    "m8-gantry": ("MISSION8_REVENGE", "M8 REV"),
    "m8-friends": ("MISSION8_REVENGE", "M8 REV"),
    "m8-kill": ("MISSION8_REVENGE", "M8 REV"),
    "m8-chase": ("MISSION8_REVENGE", "M8 REV"),
    "m8-heli": ("MISSION8_REVENGE", "M8 REV"),
    "m8-ending": ("MISSION8_REVENGE", "M8 REV"),
    "m8-epilogue": ("MISSION8_REVENGE", "M8 REV"),
    "m8-credits": ("MISSION8_REVENGE", "M8 REV"),
    "m8-duty": ("MISSION8_DUTY", "M8 DUTY"),
    "m8-mansion": ("MISSION8_DUTY", "M8 DUTY"),
    "m8-hall": ("MISSION8_DUTY", "M8 DUTY"),
    "m8-study": ("MISSION8_DUTY", "M8 DUTY"),
    "m8-helipad": ("MISSION8_DUTY", "M8 DUTY"),
    "m8-liftoff": ("MISSION8_DUTY", "M8 DUTY"),
    "m8-flight": ("MISSION8_DUTY", "M8 DUTY"),
    "m8-flight-tail": ("MISSION8_DUTY", "M8 DUTY"),
    "m8-flight-ucilev": ("MISSION8_DUTY", "M8 DUTY"),
    "m8-ridge": ("MISSION8_DUTY", "M8 DUTY"),
}


def jump_requirement(j_key):
    """Return ``(mission_key, short_label)`` required to unlock ``j_key``."""
    return JUMP_REQUIREMENTS.get(j_key, ("MISSION1", "M1"))


def _resolve_unlocked_missions(unlocked_missions):
    if unlocked_missions is not None:
        return {str(m).strip().upper() for m in unlocked_missions if str(m).strip()}
    try:
        from core import save_system as _save_sys  # lazy: keep ui.system load light
        return _save_sys.get_unlocked_missions()
    except Exception:
        return set()


def is_jump_unlocked(j_key, unlocked_missions=None):
    """Return True if jump target ``j_key`` is unlocked by completed missions."""
    req_key, _label = jump_requirement(j_key)
    unlocked = _resolve_unlocked_missions(unlocked_missions)
    return req_key in unlocked


def jump_group_progress(group_idx, unlocked_missions=None):
    """Return ``(unlocked_count, total_count)`` for a ``SETTINGS_JUMP_GROUPS`` entry."""
    unlocked = _resolve_unlocked_missions(unlocked_missions)
    _, items = SETTINGS_JUMP_GROUPS[group_idx]
    ok = sum(1 for j_key, _t, _s in items if jump_requirement(j_key)[0] in unlocked)
    return (ok, len(items))


def _draw_padlock(surf, cx, cy, color):
    """Draw a crisp 9x11 pixel-aligned padlock icon centered at ``(cx, cy)``."""
    body = pygame.Rect(cx - 4, cy - 1, 9, 7)
    pygame.draw.arc(surf, color, pygame.Rect(cx - 3, cy - 6, 7, 9), 0.0, math.pi, 1)
    pygame.draw.line(surf, color, (cx - 3, cy - 2), (cx - 3, cy - 1), 1)
    pygame.draw.line(surf, color, (cx + 3, cy - 2), (cx + 3, cy - 1), 1)
    pygame.draw.rect(surf, color, body, 1)
    surf.fill(color, (cx, cy + 1, 1, 2))

CROSSHAIR_SIZES = [3, 6, 10]

CROSSHAIR_SIZE_LABELS = ["SMALL", "MEDIUM", "LARGE"]

COLORBLIND_MODES = ["OFF", "PROTANOPIA", "DEUTERANOPIA", "TRITANOPIA"]



# ── Panel geometry - wider + taller to fit the expanded content ──

# Height bumped from 600 → 660 so the busiest tab (GAMEPLAY: 5 rows + 2

# section headers) fits without its last hint colliding with the Back/Apply

# buttons at the bottom.

SETTINGS_PANEL_W = 860

SETTINGS_PANEL_H = 660

SETTINGS_PANEL_X = WIDTH // 2 - SETTINGS_PANEL_W // 2

SETTINGS_PANEL_Y = (HEIGHT - SETTINGS_PANEL_H) // 2



# Tab bar - single row of 6 tabs

TAB_BAR_Y = SETTINGS_PANEL_Y + 76

TAB_W = SETTINGS_PANEL_W // len(SETTINGS_TABS)

settings_tab_rects = [

    pygame.Rect(SETTINGS_PANEL_X + i * TAB_W, TAB_BAR_Y, TAB_W, 34)

    for i in range(len(SETTINGS_TABS))

]



# Content area

CONTENT_Y = TAB_BAR_Y + 50

LABEL_X = SETTINGS_PANEL_X + 48

# CONTROL_X moved right so long labels ("Mute on Focus Loss", "Particle

# Density", "Colorblind Mode") don't run into the controls.

CONTROL_X = SETTINGS_PANEL_X + 460

# Each row needs room for: label/control (22px) + hint text (16px) + gap.

# 64px gives ~26px clear between the control and the next row's label.

ROW_H = 64

# Section headers sit ABOVE their first row - reserve 30px for the header

# text + divider line + breathing room so it doesn't overlap the row beneath.

SECTION_H = 30



# ── DISPLAY tab rows ── (section header "MONITOR" at top, then rows)

ROW_RES_Y = CONTENT_Y + SECTION_H

ROW_DISPLAY_Y = ROW_RES_Y + ROW_H

ROW_FRAME_RATE_Y = ROW_DISPLAY_Y + ROW_H + 8
ROW_MOBILE_FILL_Y = ROW_DISPLAY_Y + ROW_H + 16
ROW_MOBILE_PERF_Y = ROW_MOBILE_FILL_Y + ROW_H

MOBILE_FILL_LABELS = ("WIDE (16:9)", "FULL (STRETCH)", "FIT (10:7)")
MOBILE_QUALITY_LABELS = ("AUTO", "LOW", "MEDIUM", "HIGH")
FRAME_RATE_LABELS = ("60 FPS", "SCREEN")
MOBILE_FPS_LABELS = {60: "60 FPS", 30: "30 FPS (BATTERY)"}

settings_res_left_rect     = pygame.Rect(CONTROL_X, ROW_RES_Y - 4, 28, 28)

settings_res_right_rect    = pygame.Rect(CONTROL_X + 250, ROW_RES_Y - 4, 28, 28)

settings_display_left_rect = pygame.Rect(CONTROL_X, ROW_DISPLAY_Y - 4, 28, 28)

settings_display_right_rect= pygame.Rect(CONTROL_X + 250, ROW_DISPLAY_Y - 4, 28, 28)

settings_frame_rate_left   = pygame.Rect(CONTROL_X, ROW_FRAME_RATE_Y - 4, 28, 28)
settings_frame_rate_right  = pygame.Rect(CONTROL_X + 250, ROW_FRAME_RATE_Y - 4, 28, 28)
settings_mobile_fill_left  = pygame.Rect(CONTROL_X, ROW_MOBILE_FILL_Y - 4, 28, 28)
settings_mobile_fill_right = pygame.Rect(CONTROL_X + 250, ROW_MOBILE_FILL_Y - 4, 28, 28)
settings_mobile_quality_left  = pygame.Rect(CONTROL_X, ROW_MOBILE_FILL_Y - 4, 28, 28)
settings_mobile_quality_right = pygame.Rect(CONTROL_X + 250, ROW_MOBILE_FILL_Y - 4, 28, 28)
settings_mobile_res_left   = pygame.Rect(CONTROL_X, ROW_MOBILE_FILL_Y - 4, 28, 28)
settings_mobile_res_right  = pygame.Rect(CONTROL_X + 38 + 150 + 8, ROW_MOBILE_FILL_Y - 4, 28, 28)
settings_mobile_res_bar    = pygame.Rect(CONTROL_X + 38, ROW_MOBILE_FILL_Y + 3, 150, 14)
settings_mobile_fps_left   = pygame.Rect(CONTROL_X, ROW_MOBILE_FILL_Y - 4, 28, 28)
settings_mobile_fps_right  = pygame.Rect(CONTROL_X + 250, ROW_MOBILE_FILL_Y - 4, 28, 28)
settings_mobile_perf_mode_rect = pygame.Rect(CONTROL_X, ROW_MOBILE_PERF_Y - 3, 56, 26)
settings_mobile_perf_rect  = pygame.Rect(CONTROL_X, ROW_MOBILE_PERF_Y - 3, 56, 26)
settings_mobile_diag_btn   = pygame.Rect(CONTROL_X + 128, ROW_MOBILE_PERF_Y - 3, 168, 26)



# ── AUDIO tab rows ── (header "LEVELS" at CONTENT_Y, rows start below)

VOL_BAR_W = 150

VOL_BAR_X = CONTROL_X + 38

ROW_MASTER_Y = CONTENT_Y + SECTION_H

ROW_MUSIC_Y  = ROW_MASTER_Y + 50

ROW_SFX_Y    = ROW_MUSIC_Y + 50

ROW_VOICE_Y  = ROW_SFX_Y + 50

ROW_MUTE_Y   = ROW_VOICE_Y + 66

settings_master_left_rect  = pygame.Rect(CONTROL_X, ROW_MASTER_Y - 4, 28, 28)

settings_master_right_rect = pygame.Rect(VOL_BAR_X + VOL_BAR_W + 8, ROW_MASTER_Y - 4, 28, 28)

settings_master_bar_rect   = pygame.Rect(VOL_BAR_X, ROW_MASTER_Y + 3, VOL_BAR_W, 14)

settings_music_left_rect   = pygame.Rect(CONTROL_X, ROW_MUSIC_Y - 4, 28, 28)

settings_music_right_rect  = pygame.Rect(VOL_BAR_X + VOL_BAR_W + 8, ROW_MUSIC_Y - 4, 28, 28)

settings_music_bar_rect    = pygame.Rect(VOL_BAR_X, ROW_MUSIC_Y + 3, VOL_BAR_W, 14)

settings_sfx_left_rect     = pygame.Rect(CONTROL_X, ROW_SFX_Y - 4, 28, 28)

settings_sfx_right_rect    = pygame.Rect(VOL_BAR_X + VOL_BAR_W + 8, ROW_SFX_Y - 4, 28, 28)

settings_sfx_bar_rect      = pygame.Rect(VOL_BAR_X, ROW_SFX_Y + 3, VOL_BAR_W, 14)

settings_voice_left_rect   = pygame.Rect(CONTROL_X, ROW_VOICE_Y - 4, 28, 28)

settings_voice_right_rect  = pygame.Rect(VOL_BAR_X + VOL_BAR_W + 8, ROW_VOICE_Y - 4, 28, 28)

settings_voice_bar_rect    = pygame.Rect(VOL_BAR_X, ROW_VOICE_Y + 3, VOL_BAR_W, 14)

settings_mute_rect         = pygame.Rect(CONTROL_X, ROW_MUTE_Y - 3, 56, 26)

ROW_DYN_MUSIC_Y = ROW_MUTE_Y + ROW_H

settings_dyn_music_rect    = pygame.Rect(CONTROL_X, ROW_DYN_MUSIC_Y - 3, 56, 26)



# ── GAMEPLAY tab rows ── (compact pitch so COMBAT + PRESENTATION + hints fit cleanly inside plate)
_GP_ROW_H            = 50
ROW_CROSSHAIR_Y      = CONTENT_Y + 22
ROW_CROSSHAIR_SIZE_Y = ROW_CROSSHAIR_Y + _GP_ROW_H
ROW_AUTO_RELOAD_Y    = ROW_CROSSHAIR_SIZE_Y + _GP_ROW_H
ROW_AIM_ASSIST_Y     = ROW_AUTO_RELOAD_Y + _GP_ROW_H
ROW_SUBTITLES_Y      = ROW_AIM_ASSIST_Y + _GP_ROW_H + 26
settings_crosshair_rect      = pygame.Rect(CONTROL_X, ROW_CROSSHAIR_Y - 3, 56, 26)
settings_crosshair_size_left = pygame.Rect(CONTROL_X, ROW_CROSSHAIR_SIZE_Y - 4, 28, 28)
settings_crosshair_size_right= pygame.Rect(CONTROL_X + 250, ROW_CROSSHAIR_SIZE_Y - 4, 28, 28)
settings_auto_reload_rect    = pygame.Rect(CONTROL_X, ROW_AUTO_RELOAD_Y - 3, 56, 26)
settings_aim_assist_rect     = pygame.Rect(CONTROL_X, ROW_AIM_ASSIST_Y - 3, 56, 26)
settings_subtitles_rect      = pygame.Rect(CONTROL_X, ROW_SUBTITLES_Y - 3, 56, 26)

# RPE6 P9: dialogue typewriter rate (row under Subtitles)
ROW_TEXT_SPEED_Y             = ROW_SUBTITLES_Y + _GP_ROW_H
settings_text_speed_left     = pygame.Rect(CONTROL_X, ROW_TEXT_SPEED_Y - 4, 28, 28)
settings_text_speed_right    = pygame.Rect(CONTROL_X + 250, ROW_TEXT_SPEED_Y - 4, 28, 28)
TEXT_SPEED_LABELS            = ("SLOW", "NORMAL", "FAST")

# Subtitle & objective language stepper (row under Text Speed)
ROW_SUBTITLE_LANG_Y          = ROW_TEXT_SPEED_Y + _GP_ROW_H
settings_subtitle_lang_left  = pygame.Rect(CONTROL_X, ROW_SUBTITLE_LANG_Y - 4, 28, 28)
settings_subtitle_lang_right = pygame.Rect(CONTROL_X + 250, ROW_SUBTITLE_LANG_Y - 4, 28, 28)
SUBTITLE_LANG_CODES          = ("en", "ro")
SUBTITLE_LANG_LABELS         = ("ENGLISH", "ROMÂNĂ")



# ── GRAPHICS tab rows ── (compact pitch so IMAGE + POST + 3D EFFECTS fit cleanly)
_G_ROW_H            = 52
ROW_BRIGHTNESS_Y    = CONTENT_Y + 24
ROW_SCANLINES_Y     = ROW_BRIGHTNESS_Y + _G_ROW_H + 24
ROW_GRAIN_Y         = ROW_SCANLINES_Y + _G_ROW_H
ROW_PARTICLES_Y     = ROW_GRAIN_Y + _G_ROW_H
settings_brightness_left  = pygame.Rect(CONTROL_X, ROW_BRIGHTNESS_Y - 4, 28, 28)
settings_brightness_right = pygame.Rect(VOL_BAR_X + VOL_BAR_W + 8, ROW_BRIGHTNESS_Y - 4, 28, 28)
settings_brightness_bar   = pygame.Rect(VOL_BAR_X, ROW_BRIGHTNESS_Y + 3, VOL_BAR_W, 14)
settings_scanlines_rect   = pygame.Rect(CONTROL_X, ROW_SCANLINES_Y - 3, 56, 26)
settings_grain_rect       = pygame.Rect(CONTROL_X, ROW_GRAIN_Y - 3, 56, 26)
settings_particles_left   = pygame.Rect(CONTROL_X, ROW_PARTICLES_Y - 4, 28, 28)
settings_particles_right  = pygame.Rect(VOL_BAR_X + VOL_BAR_W + 8, ROW_PARTICLES_Y - 4, 28, 28)
settings_particles_bar    = pygame.Rect(VOL_BAR_X, ROW_PARTICLES_Y + 3, VOL_BAR_W, 14)

# quality_3d tier (0/1/2/3): 3D render resolution + lights/shadows/volumetrics preset
ROW_QUALITY_3D_Y          = ROW_PARTICLES_Y + _G_ROW_H
settings_quality_3d_left  = pygame.Rect(CONTROL_X, ROW_QUALITY_3D_Y - 4, 28, 28)
settings_quality_3d_right = pygame.Rect(CONTROL_X + 250, ROW_QUALITY_3D_Y - 4, 28, 28)
QUALITY_3D_LABELS         = ("LOW (2D)", "MEDIUM", "HIGH", "ULTRA")

# Granular 3D effect toggles (compact 3+2 grid below 3D Quality)
ROW_GFX_FX_HDR_Y          = ROW_QUALITY_3D_Y + 56
ROW_GFX_FX1_Y             = ROW_GFX_FX_HDR_Y + 22
ROW_GFX_FX2_Y             = ROW_GFX_FX1_Y + 34
_GFX_C0, _GFX_C1, _GFX_C2 = LABEL_X, LABEL_X + 262, LABEL_X + 524
settings_gfx_volumetrics_rect = pygame.Rect(_GFX_C0 + 132, ROW_GFX_FX1_Y - 2, 52, 24)
settings_gfx_ssr_rect         = pygame.Rect(_GFX_C1 + 132, ROW_GFX_FX1_Y - 2, 52, 24)
settings_gfx_aa_rect          = pygame.Rect(_GFX_C2 + 132, ROW_GFX_FX1_Y - 2, 52, 24)
settings_gfx_shadows_rect     = pygame.Rect(_GFX_C0 + 132, ROW_GFX_FX2_Y - 2, 52, 24)
settings_gfx_camera_fx_rect   = pygame.Rect(_GFX_C1 + 132, ROW_GFX_FX2_Y - 2, 52, 24)



# ── CONTROLS tab rows ── (header "MOUSE" at top, "KEYBINDS" after invert)

ROW_MOUSE_SENS_Y = CONTENT_Y + SECTION_H

ROW_INVERT_Y     = ROW_MOUSE_SENS_Y + ROW_H

settings_mouse_sens_left  = pygame.Rect(CONTROL_X, ROW_MOUSE_SENS_Y - 4, 28, 28)

settings_mouse_sens_right = pygame.Rect(VOL_BAR_X + VOL_BAR_W + 8, ROW_MOUSE_SENS_Y - 4, 28, 28)

settings_mouse_sens_bar   = pygame.Rect(VOL_BAR_X, ROW_MOUSE_SENS_Y + 3, VOL_BAR_W, 14)

settings_invert_rect      = pygame.Rect(CONTROL_X, ROW_INVERT_Y - 3, 56, 26)
settings_mobile_aim_assist_rect = pygame.Rect(CONTROL_X, ROW_INVERT_Y - 3, 56, 26)



# ── ACCESSIBILITY tab rows ── (compact pitch so MOTION/VISION/RADIO/COMFORT fit cleanly inside plate)
ROW_REDUCED_MOTION_Y = CONTENT_Y + 22
ROW_COLORBLIND_Y     = ROW_REDUCED_MOTION_Y + 76
settings_reduced_motion_rect  = pygame.Rect(CONTROL_X, ROW_REDUCED_MOTION_Y - 3, 56, 26)
settings_colorblind_left      = pygame.Rect(CONTROL_X, ROW_COLORBLIND_Y - 4, 28, 28)
settings_colorblind_right     = pygame.Rect(CONTROL_X + 250, ROW_COLORBLIND_Y - 4, 28, 28)
# Radio widget prefs (polish pass T6): own "RADIO" section under VISION.
ROW_RADIO_SIZE_Y     = ROW_COLORBLIND_Y + 76
ROW_RADIO_NAMES_Y    = ROW_RADIO_SIZE_Y + 52
settings_radio_size_left     = pygame.Rect(CONTROL_X, ROW_RADIO_SIZE_Y - 4, 28, 28)
settings_radio_size_right    = pygame.Rect(CONTROL_X + 250, ROW_RADIO_SIZE_Y - 4, 28, 28)
settings_radio_names_rect    = pygame.Rect(CONTROL_X, ROW_RADIO_NAMES_Y - 3, 56, 26)

# RPE6 P9 COMFORT rows (fits cleanly above plate bottom y=566)
ROW_COMFORT_Y        = ROW_RADIO_NAMES_Y + 52
ROW_FLASH_Y          = ROW_COMFORT_Y + 24
ROW_SHAKE_Y          = ROW_FLASH_Y + 42
settings_flash_rect        = pygame.Rect(CONTROL_X, ROW_FLASH_Y - 3, 56, 26)
# RPE6 P9: CONTROLS-tab binding badges (filled per frame by draw_settings)
settings_binding_rects: dict = {}
settings_binding_reset_rect = pygame.Rect(0, 0, 150, 31)
# Save-safe chapter jump tab hitboxes (filled per frame by draw_settings)
settings_jump_group_rects: list = []
settings_jump_item_rects: list = []
settings_shake_left        = pygame.Rect(CONTROL_X, ROW_SHAKE_Y - 4, 28, 28)
settings_shake_right       = pygame.Rect(CONTROL_X + 250, ROW_SHAKE_Y - 4, 28, 28)



# ── Pre-rendered surfaces ──

# Volume/brightness bar gradient (orange → yellow)

_VOL_GRADIENT = pygame.Surface((VOL_BAR_W, 14))
for vx in range(VOL_BAR_W):
    t = vx / max(1, VOL_BAR_W - 1)
    pygame.draw.line(_VOL_GRADIENT, (int(150 + t * 105), int(80 + t * 96), int(20 + t * 44)),
                     (vx, 0), (vx, 13))

# CRT scanline overlay for the settings panel - thin horizontal lines every 3px

_CRT_SCANLINES = pygame.Surface((SETTINGS_PANEL_W, SETTINGS_PANEL_H), pygame.SRCALPHA)

for y in range(0, SETTINGS_PANEL_H, 3):

    pygame.draw.line(_CRT_SCANLINES, (0, 0, 0, 28), (0, y), (SETTINGS_PANEL_W, y), 1)



# Settings panel background - dark CRT phosphor with a green-tinted border

_settings_overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)

_settings_overlay.fill((*_K.INK, 110))

_settings_panel = pygame.Surface((SETTINGS_PANEL_W, SETTINGS_PANEL_H), pygame.SRCALPHA)

_settings_panel.fill((*_K.PLATE, 248))

# Double border: outer green phosphor, inner darker

pygame.draw.rect(_settings_panel, _K.EDGE_HI, (0, 0, SETTINGS_PANEL_W, SETTINGS_PANEL_H), 2)

pygame.draw.rect(_settings_panel, _K.EDGE, (3, 3, SETTINGS_PANEL_W - 6, SETTINGS_PANEL_H - 6), 1)



# ── Buttons ──

settings_back_btn = ModernButton(

    SETTINGS_PANEL_X + SETTINGS_PANEL_W // 2 - 230,

    SETTINGS_PANEL_Y + SETTINGS_PANEL_H - 52,

    "BACK",

)

settings_apply_btn = ModernButton(

    SETTINGS_PANEL_X + SETTINGS_PANEL_W // 2 + 10,

    SETTINGS_PANEL_Y + SETTINGS_PANEL_H - 52,

    "APPLY",

)

for _button, _x in ((settings_back_btn, SETTINGS_PANEL_X + 48),
                    (settings_apply_btn, SETTINGS_PANEL_X + SETTINGS_PANEL_W - 258)):
    _button.x, _button.y = _x, SETTINGS_PANEL_Y + SETTINGS_PANEL_H - 48
    _button.width, _button.height = 210, 36
    _button.rect = pygame.Rect(_button.x, _button.y, 210, 36)

server_back_btn = ModernButton(0, 0, "BACK")





# ─────────────────────────────────────────────

# CRT terminal drawing helpers

# ─────────────────────────────────────────────

def _draw_arrow_btn(rect, sym):

    """Arrow button with CRT phosphor glow on hover."""

    hover = rect.collidepoint(get_scaled_mouse())

    bg = _HOT_BG if hover else _K.PLATE_HI

    pygame.draw.rect(screen, bg, rect)

    border_col = _K.AMBER if hover else _IDLE_EDGE

    pygame.draw.rect(screen, border_col, rect, 1)

    c = font_btn.render(sym, True, _K.AMBER if hover else (200, 194, 180))

    screen.blit(c, (rect.centerx - c.get_width() // 2, rect.centery - c.get_height() // 2))





def _draw_volume_slider(label, bar_rect, left_rect, right_rect, value, row_y):

    """Volume/brightness slider with CRT phosphor fill."""

    screen.blit(font_terminal_small.render(label, True, _K.TEXT), (LABEL_X, row_y + 3))

    _draw_arrow_btn(left_rect, "<")

    pygame.draw.rect(screen, _WELL, bar_rect)

    value = max(0, min(100, int(value)))
    fill_w = int(bar_rect.width * value / 100)

    if fill_w > 0:

        screen.blit(_VOL_GRADIENT, bar_rect.topleft, (0, 0, fill_w, bar_rect.height))

    pygame.draw.rect(screen, _IDLE_EDGE, bar_rect, 1)
    thumb_x = bar_rect.x + int((bar_rect.width - 4) * value / 100)
    pygame.draw.rect(screen, (255, 214, 150), (thumb_x, bar_rect.y - 3, 4, bar_rect.height + 6))

    _draw_arrow_btn(right_rect, ">")

    pct = font_terminal.render(_T("sys.value_3", value=value), True, _K.AMBER)

    screen.blit(pct, (right_rect.right + 12, row_y))





def _draw_toggle(label, rect, value, row_y):

    """CRT toggle switch - green when ON, dim when OFF."""

    screen.blit(font_terminal_small.render(label, True, _K.TEXT), (LABEL_X, row_y + 3))

    hover = rect.collidepoint(get_scaled_mouse())

    on_col = (88, 56, 18) if value else _K.PLATE_HI

    border_col = _K.AMBER if (hover or value) else _IDLE_EDGE

    pygame.draw.rect(screen, on_col, rect)

    pygame.draw.rect(screen, border_col, rect, 1)

    # Knob

    knob_x = rect.right - 22 if value else rect.x + 4

    pygame.draw.rect(screen, _K.TEXT if value else (110, 106, 98),

                     (knob_x, rect.y + 4, 18, rect.height - 8))

    state_label = "ON" if value else "OFF"

    s = font_terminal_small.render(state_label, True, _K.AMBER if value else _K.DIM)

    screen.blit(s, (rect.right + 12, row_y + 3))





def _draw_stepper(label, left_rect, right_rect, value_str, row_y):

    """Stepper control: < VALUE >  for enumerated settings (resolution, mode, etc.)."""

    screen.blit(font_terminal_small.render(label, True, _K.TEXT), (LABEL_X, row_y + 3))

    _draw_arrow_btn(left_rect, "<")

    val_surf = font_terminal.render(value_str, True, _K.AMBER)

    val_cx = (left_rect.right + right_rect.left) // 2

    screen.blit(val_surf, (val_cx - val_surf.get_width() // 2, row_y))

    _draw_arrow_btn(right_rect, ">")





def _draw_section_header(text, y):

    """Small green section divider with a label - groups related settings."""

    header = font_terminal_small.render(text, True, _K.AMBER)

    screen.blit(header, (LABEL_X, y))

    line_y = y + header.get_height() + 2

    pygame.draw.line(screen, _K.EDGE, (LABEL_X, line_y),

                     (SETTINGS_PANEL_X + SETTINGS_PANEL_W - 48, line_y), 1)





def _draw_hint(text, y):

    """Dim helper text under a setting."""

    hint = font_terminal_small.render(text, True, _K.DIM)

    screen.blit(hint, (LABEL_X, y))





def draw_settings(active_tab, display_mode, res_idx,

                  master_volume, music_volume, sfx_volume, mute_on_focus_loss,

                  crosshair, crosshair_size, auto_reload, aim_assist, subtitles,

                  brightness, scanlines, grain, particle_density,

                  mouse_sensitivity, invert_mouse,

                  reduced_motion, colorblind_mode,
                  shake_scale=100, flash_reduction=False, text_speed=1,
                  dynamic_music=True, quality_3d=2,
                  gfx_volumetrics=True, gfx_ssr=True, gfx_aa=True,
                  gfx_shadows=True, gfx_camera_fx=True,
                  voice_volume=85,
                  mobile_fill_mode=0, mobile_perf_hud=False,
                  mobile_quality=0, mobile_res_scale=100,
                  mobile_fps_cap=60, mobile_perf_mode=False,
                  save_status="CONFIG SYNCED", save_failed=False,
                  bindings=None, binding_capture=None,
                  jump_group=0, save_locked=False,
                  unlocked_missions=None,
                  subtitle_lang="en", frame_rate_screen=False):

    """Render the local tactical configuration console without changing other menus."""
    global screen
    # Display switches rebind config.screen; do not retain a stale import snapshot.
    from core import config as _config
    screen = _config.screen

    screen.blit(_settings_overlay, (0, 0))

    screen.blit(_settings_panel, (SETTINGS_PANEL_X, SETTINGS_PANEL_Y))



    # Field-console hierarchy: equipment label, title, restrained serial mark.
    pygame.draw.rect(screen, _K.ORANGE, (SETTINGS_PANEL_X, SETTINGS_PANEL_Y, 4, 64))
    _K.text(screen, _T("sys.acaristan_field_equipment"), SETTINGS_PANEL_X + 32,
            SETTINGS_PANEL_Y + 12, 11, _K.AMBER, "bold")
    title_f = _K.font(28, "display")
    title = _T("sys.system_configuration")
    screen.blit(title_f.render(title, True, (0, 0, 0)), (SETTINGS_PANEL_X + 34, SETTINGS_PANEL_Y + 24))
    screen.blit(title_f.render(title, True, _K.TEXT), (SETTINGS_PANEL_X + 32, SETTINGS_PANEL_Y + 22))
    serial = _K.font(11, "bold").render(_T("sys.local_profile_01"), True, _K.AMBER)
    chip = pygame.Rect(0, SETTINGS_PANEL_Y + 18, serial.get_width() + 22, 22)
    chip.right = SETTINGS_PANEL_X + SETTINGS_PANEL_W - 32
    pygame.draw.rect(screen, _K.PLATE_HI, chip)
    pygame.draw.rect(screen, _K.EDGE_HI, chip, 1)
    screen.blit(serial, (chip.x + 11, chip.y + 4))
    pygame.draw.line(screen, _K.EDGE,
                     (SETTINGS_PANEL_X + 32, SETTINGS_PANEL_Y + 68),
                     (SETTINGS_PANEL_X + SETTINGS_PANEL_W - 32, SETTINGS_PANEL_Y + 68))
    # Inner content plate and hardware corner marks.
    plate = pygame.Rect(SETTINGS_PANEL_X + 24, CONTENT_Y - 6,
                        SETTINGS_PANEL_W - 48, 426)
    pygame.draw.rect(screen, _WELL, plate)
    pygame.draw.rect(screen, _K.EDGE, plate, 1)
    for x, y, dx, dy in [(SETTINGS_PANEL_X, SETTINGS_PANEL_Y, 1, 1),
                         (SETTINGS_PANEL_X + SETTINGS_PANEL_W - 1, SETTINGS_PANEL_Y, -1, 1),
                         (SETTINGS_PANEL_X, SETTINGS_PANEL_Y + SETTINGS_PANEL_H - 1, 1, -1),
                         (SETTINGS_PANEL_X + SETTINGS_PANEL_W - 1, SETTINGS_PANEL_Y + SETTINGS_PANEL_H - 1, -1, -1)]:
        pygame.draw.line(screen, _K.AMBER, (x, y), (x + dx * 15, y), 2)
        pygame.draw.line(screen, _K.AMBER, (x, y), (x, y + dy * 15), 2)

    # ── Tab bar ──

    mouse = get_scaled_mouse()
    _unlocked_set = _resolve_unlocked_missions(unlocked_missions)
    _total_jump_items = sum(len(it) for _lbl, it in SETTINGS_JUMP_GROUPS)
    _total_jump_ok = sum(
        1 for _lbl, it in SETTINGS_JUMP_GROUPS
        for j_k, _jt, _js in it
        if jump_requirement(j_k)[0] in _unlocked_set
    )

    for i, (rect, label) in enumerate(zip(settings_tab_rects, SETTINGS_TABS)):

        is_active = (i == active_tab)

        hover = rect.collidepoint(mouse)

        jump_all_locked = (i == 6 and _total_jump_ok == 0)

        bg = _HOT_BG if is_active else ((26, 22, 17) if hover else _WELL)

        pygame.draw.rect(screen, bg, rect)

        if is_active:

            pygame.draw.rect(screen, _K.AMBER, (rect.x, rect.bottom - 3, rect.width, 3))

        else:

            pygame.draw.line(screen, _K.EDGE, (rect.x, rect.bottom), (rect.right, rect.bottom), 1)

        if jump_all_locked:
            col = (156, 134, 98) if (is_active or hover) else (106, 98, 86)
        else:
            col = _K.AMBER if is_active else (_K.TEXT if hover else _K.DIM)

        ts = font_terminal_small.render(_T("sys.session_row", n="{:02}".format(i + 1), label=label), True, col)

        if jump_all_locked:
            total_w = ts.get_width() + 14
            tx = rect.centerx - total_w // 2
            screen.blit(ts, (tx, rect.centery - ts.get_height() // 2))
            _draw_padlock(screen, tx + ts.get_width() + 9, rect.centery, col)
        else:
            screen.blit(ts, (rect.centerx - ts.get_width() // 2, rect.centery - ts.get_height() // 2))



    # ── Tab content ──

    if active_tab == 0:

        # DISPLAY
        _show_mob_disp = False
        try:
            from mobile import is_mobile as _is_mob_disp
            _show_mob_disp = _is_mob_disp()
        except Exception:
            pass
        if _show_mob_disp:
            _draw_section_header("MOBILE DISPLAY & PERFORMANCE", CONTENT_Y)
            _m_step = 56
            _mf_y = CONTENT_Y + 26
            _mq_y = _mf_y + _m_step
            _mr_y = _mq_y + _m_step
            _mr_fps_y = _mr_y + _m_step
            _mpm_y = _mr_fps_y + _m_step
            _mp_y = _mpm_y + _m_step

            settings_mobile_fill_left.update(CONTROL_X, _mf_y - 4, 28, 28)
            settings_mobile_fill_right.update(CONTROL_X + 250, _mf_y - 4, 28, 28)
            settings_mobile_quality_left.update(CONTROL_X, _mq_y - 4, 28, 28)
            settings_mobile_quality_right.update(CONTROL_X + 250, _mq_y - 4, 28, 28)
            settings_mobile_res_left.update(CONTROL_X, _mr_y - 4, 28, 28)
            settings_mobile_res_bar.update(VOL_BAR_X, _mr_y + 3, VOL_BAR_W, 14)
            settings_mobile_res_right.update(VOL_BAR_X + VOL_BAR_W + 8, _mr_y - 4, 28, 28)
            settings_mobile_fps_left.update(CONTROL_X, _mr_fps_y - 4, 28, 28)
            settings_mobile_fps_right.update(CONTROL_X + 250, _mr_fps_y - 4, 28, 28)
            settings_mobile_perf_mode_rect.update(CONTROL_X, _mpm_y - 3, 56, 26)
            settings_mobile_perf_rect.update(CONTROL_X, _mp_y - 3, 56, 26)
            settings_mobile_diag_btn.update(CONTROL_X + 128, _mp_y - 3, 168, 26)

            _mf_idx = max(0, min(int(mobile_fill_mode), len(MOBILE_FILL_LABELS) - 1))
            _draw_stepper("Screen Fill", settings_mobile_fill_left, settings_mobile_fill_right,
                          MOBILE_FILL_LABELS[_mf_idx], _mf_y)
            _draw_hint("WIDE trims black bars; FULL stretches edge-to-edge; FIT keeps 10:7.",
                       _mf_y + 30)

            _mq_idx = max(0, min(int(mobile_quality), len(MOBILE_QUALITY_LABELS) - 1))
            _draw_stepper("Graphics Quality", settings_mobile_quality_left, settings_mobile_quality_right,
                          MOBILE_QUALITY_LABELS[_mq_idx], _mq_y)
            _draw_hint("AUTO picks your phone tier & adapts; LOW/MED/HIGH lock a fixed tier.",
                       _mq_y + 30)

            _m_res = max(50, min(100, int(mobile_res_scale)))
            _draw_volume_slider("3D Resolution", settings_mobile_res_bar,
                                settings_mobile_res_left, settings_mobile_res_right,
                                _m_res, _mr_y)
            _draw_hint("Scales internal 3D buffer (50-100%). Lower = cooler & smoother.",
                       _mr_y + 30)

            _mfps = 30 if int(mobile_fps_cap) <= 30 else 60
            _draw_stepper("Frame Rate", settings_mobile_fps_left, settings_mobile_fps_right,
                          MOBILE_FPS_LABELS.get(_mfps, "60 FPS"), _mr_fps_y)
            _draw_hint("30 FPS halves GPU load & heat while keeping full real-time speed.",
                       _mr_fps_y + 30)

            _draw_toggle("Performance Mode", settings_mobile_perf_mode_rect, bool(mobile_perf_mode), _mpm_y)
            _draw_hint("Allows automatic 2D fallback in slow top-down scenes.", _mpm_y + 30)

            _draw_toggle("Perf HUD", settings_mobile_perf_rect, bool(mobile_perf_hud), _mp_y)
            _diag_hov = settings_mobile_diag_btn.collidepoint(get_scaled_mouse())
            pygame.draw.rect(screen, _HOT_BG if _diag_hov else _WELL, settings_mobile_diag_btn)
            pygame.draw.rect(screen, _K.AMBER if _diag_hov else _IDLE_EDGE, settings_mobile_diag_btn, 1)
            _dt = font_terminal_small.render("EXPORT REPORT", True, _K.AMBER if _diag_hov else _K.TEXT)
            screen.blit(_dt, (settings_mobile_diag_btn.centerx - _dt.get_width() // 2,
                              settings_mobile_diag_btn.centery - _dt.get_height() // 2))
            _draw_hint("Perf HUD shows live FPS; EXPORT saves device JSON diagnostics.", _mp_y + 30)
        else:
            _draw_section_header("MONITOR", CONTENT_Y)

            screen.blit(font_terminal_small.render(_T("sys.logical_canvas"), True, _K.TEXT), (LABEL_X, ROW_RES_Y + 3))
            screen.blit(font_terminal.render(_T("sys.1000_x_700"), True, (200, 194, 180)), (CONTROL_X, ROW_RES_Y))
            _draw_hint("Fixed render canvas; the window scales without changing gameplay.", ROW_RES_Y + 30)
            _draw_stepper("Display Mode", settings_display_left_rect, settings_display_right_rect,
                          DISPLAY_MODES[max(0, min(display_mode, len(DISPLAY_MODES) - 1))], ROW_DISPLAY_Y)
            _draw_hint("Fullscreen uses your desktop. Windowed mode is freely resizable.", ROW_DISPLAY_Y + 36)
            _draw_stepper("Frame Rate", settings_frame_rate_left, settings_frame_rate_right,
                          FRAME_RATE_LABELS[bool(frame_rate_screen)], ROW_FRAME_RATE_Y)
            _draw_hint("SCREEN is smoother in top-down missions on displays above 60 Hz.", ROW_FRAME_RATE_Y + 36)
            _draw_section_header("DISPLAY PROCEDURE", ROW_FRAME_RATE_Y + 94)
            _draw_hint("F11 switches modes. Image effects are in 04 IMAGE.", ROW_FRAME_RATE_Y + 126)
            _draw_hint("Changes preview immediately; APPLY writes the local profile.", ROW_FRAME_RATE_Y + 150)



    elif active_tab == 1:

        # AUDIO

        _draw_section_header("LEVELS", CONTENT_Y)

        _draw_volume_slider("Master Volume", settings_master_bar_rect,

                            settings_master_left_rect, settings_master_right_rect,

                            master_volume, ROW_MASTER_Y)

        _draw_volume_slider("Music Volume", settings_music_bar_rect,

                            settings_music_left_rect, settings_music_right_rect,

                            music_volume, ROW_MUSIC_Y)

        _draw_volume_slider("SFX Volume", settings_sfx_bar_rect,

                            settings_sfx_left_rect, settings_sfx_right_rect,

                            sfx_volume, ROW_SFX_Y)

        _draw_volume_slider("Voice Volume", settings_voice_bar_rect,

                            settings_voice_left_rect, settings_voice_right_rect,

                            voice_volume, ROW_VOICE_Y)

        _draw_hint("Set to 0% for captions only (keeps SFX and music).", ROW_VOICE_Y + 32)

        _draw_toggle("Mute on Focus Loss", settings_mute_rect,

                     mute_on_focus_loss, ROW_MUTE_Y)

        _mob_aud_hint = "Silences all audio when the window loses focus."
        try:
            from mobile import is_mobile as _is_mob_aud
            if _is_mob_aud():
                _mob_aud_hint = "Silences all audio when the app moves to the background."
        except Exception:
            pass
        _draw_hint(_mob_aud_hint, ROW_MUTE_Y + 32)

        _draw_toggle("Dynamic Music", settings_dyn_music_rect, dynamic_music, ROW_DYN_MUSIC_Y)

        _draw_hint("Plays the soundtrack in quiet stretches and fights.", ROW_DYN_MUSIC_Y + 32)



    elif active_tab == 2:
        # GAMEPLAY
        _draw_section_header("COMBAT", CONTENT_Y - 2)
        _draw_toggle("Crosshair", settings_crosshair_rect, crosshair, ROW_CROSSHAIR_Y)
        _draw_stepper("Crosshair Size", settings_crosshair_size_left, settings_crosshair_size_right,
                      CROSSHAIR_SIZE_LABELS[CROSSHAIR_SIZES.index(crosshair_size)] if crosshair_size in CROSSHAIR_SIZES else "MEDIUM",
                      ROW_CROSSHAIR_SIZE_Y)
        _draw_toggle("Auto-Reload", settings_auto_reload_rect, auto_reload, ROW_AUTO_RELOAD_Y)
        _draw_hint("Automatically reload when the magazine runs dry.", ROW_AUTO_RELOAD_Y + 28)
        _draw_toggle("Aim Assist", settings_aim_assist_rect, aim_assist, ROW_AIM_ASSIST_Y)
        _draw_hint("Subtly pulls the aim toward nearby enemies.", ROW_AIM_ASSIST_Y + 28)
        _draw_section_header("PRESENTATION", ROW_SUBTITLES_Y - 24)
        _draw_toggle("Subtitles", settings_subtitles_rect, subtitles, ROW_SUBTITLES_Y)
        _draw_hint("Shows spoken dialogue as on-screen text.", ROW_SUBTITLES_Y + 28)
        _draw_stepper("Text Speed", settings_text_speed_left, settings_text_speed_right,
                      TEXT_SPEED_LABELS[text_speed] if text_speed in (0, 1, 2) else "NORMAL",
                      ROW_TEXT_SPEED_Y)
        _draw_hint("Typewriter speed for dialogue and briefings.", ROW_TEXT_SPEED_Y + 28)
        _lang_idx = SUBTITLE_LANG_CODES.index(subtitle_lang) if subtitle_lang in SUBTITLE_LANG_CODES else 0
        _draw_stepper("Subtitle Language", settings_subtitle_lang_left, settings_subtitle_lang_right,
                      SUBTITLE_LANG_LABELS[_lang_idx], ROW_SUBTITLE_LANG_Y)
        _draw_hint("Language for dialogue subtitles, radio, and objectives.", ROW_SUBTITLE_LANG_Y + 28)



    elif active_tab == 3:

        # GRAPHICS

        _draw_section_header("IMAGE", CONTENT_Y - 2)
        _draw_volume_slider("Brightness", settings_brightness_bar,
                            settings_brightness_left, settings_brightness_right,
                            brightness, ROW_BRIGHTNESS_Y)
        _draw_hint("Adjusts the overall image brightness. 50 = default.", ROW_BRIGHTNESS_Y + 30)

        _draw_section_header("POST-PROCESSING", ROW_SCANLINES_Y - 24)
        _draw_toggle("Scanlines", settings_scanlines_rect, scanlines, ROW_SCANLINES_Y)
        _draw_hint("CRT horizontal scanline overlay.", ROW_SCANLINES_Y + 30)
        _draw_toggle("Film Grain", settings_grain_rect, grain, ROW_GRAIN_Y)
        _draw_hint("Animated grain texture over the screen.", ROW_GRAIN_Y + 30)
        _draw_volume_slider("Particle Density", settings_particles_bar,
                            settings_particles_left, settings_particles_right,
                            particle_density, ROW_PARTICLES_Y)
        _draw_hint("Scales particles and persistent decals.", ROW_PARTICLES_Y + 30)
        _draw_stepper("3D Quality", settings_quality_3d_left, settings_quality_3d_right,
                      QUALITY_3D_LABELS[quality_3d] if 0 <= quality_3d < len(QUALITY_3D_LABELS) else "HIGH",
                      ROW_QUALITY_3D_Y)
        _draw_hint("ULTRA maxes shadows & beams; MEDIUM renders smaller; LOW = 2D.", ROW_QUALITY_3D_Y + 30)

        _is_mob_img = False
        try:
            from mobile import is_mobile as _is_mob_img_fn
            _is_mob_img = _is_mob_img_fn()
        except Exception:
            pass
        if _is_mob_img:
            _draw_section_header("MOBILE 3D TUNING", ROW_GFX_FX_HDR_Y)
            _draw_hint("Mobile quality, 3D resolution, FPS cap & Performance Mode live in 01 VIDEO.",
                       ROW_GFX_FX1_Y + 4)
        else:
            _draw_section_header("3D EFFECTS", ROW_GFX_FX_HDR_Y)
            for _lbl, _rect, _val, _lx, _ry in (
                ("Volumetrics", settings_gfx_volumetrics_rect, gfx_volumetrics, _GFX_C0, ROW_GFX_FX1_Y),
                ("Reflections", settings_gfx_ssr_rect, gfx_ssr, _GFX_C1, ROW_GFX_FX1_Y),
                ("Silhouette AA", settings_gfx_aa_rect, gfx_aa, _GFX_C2, ROW_GFX_FX1_Y),
                ("Shadows", settings_gfx_shadows_rect, gfx_shadows, _GFX_C0, ROW_GFX_FX2_Y),
                ("Camera FX", settings_gfx_camera_fx_rect, gfx_camera_fx, _GFX_C1, ROW_GFX_FX2_Y),
            ):
                screen.blit(font_terminal_small.render(_lbl, True, _K.TEXT), (_lx, _ry + 2))
                _on_col = (54, 42, 24) if _val else _WELL
                _bdr = _K.AMBER if _val else _K.EDGE
                pygame.draw.rect(screen, _on_col, _rect)
                pygame.draw.rect(screen, _bdr, _rect, 1)
                _kx = _rect.right - 20 if _val else _rect.x + 4
                pygame.draw.rect(screen, _K.TEXT if _val else (110, 106, 98),
                                 (_kx, _rect.y + 4, 16, _rect.height - 8))
                screen.blit(font_terminal_small.render("ON" if _val else "OFF", True,
                                                       _K.AMBER if _val else _K.DIM),
                            (_rect.right + 8, _ry + 2))



    elif active_tab == 4:

        # CONTROLS: Mobile shows Touch Controls + Aim Assist + Touch Control Map
        # (no PC keyboard bindings); desktop PC shows live key remapping.
        _is_mob_ctl = False
        try:
            from mobile import is_mobile as _is_mob_ctl_fn
            _is_mob_ctl = _is_mob_ctl_fn()
        except Exception:
            pass
        if _is_mob_ctl:
            settings_binding_rects.clear()
            _draw_section_header("TOUCH CONTROLS & AIM", CONTENT_Y)
            _draw_volume_slider(
                "Touch Sensitivity",
                settings_mouse_sens_bar,
                settings_mouse_sens_left, settings_mouse_sens_right,
                mouse_sensitivity, ROW_MOUSE_SENS_Y,
            )
            _draw_hint("Scales 3D camera swipe speed (ADS automatically slows for precision).", ROW_MOUSE_SENS_Y + 32)
            _draw_toggle("Aim Assist", settings_mobile_aim_assist_rect, aim_assist, ROW_INVERT_Y)
            _draw_hint("Sticky auto-lock on FIRE tap and target magnetism in 2D & 3D.", ROW_INVERT_Y + 30)

            _map_hdr_y = ROW_INVERT_Y + 66
            _draw_section_header("TOUCH CONTROL LAYOUT", _map_hdr_y)
            _touch_guide = [
                ("LEFT STICK", "Move  ·  push edge to sprint"),
                ("FIRE STICK (2D)", "Tap: auto-lock  ·  drag: 360 aim"),
                ("RIGHT SWIPE (3D)", "Camera look & aim"),
                ("ADS (3D)", "Tap to toggle aim down sights"),
                ("MOL / BRK", "Throw Molotov or Brick"),
                ("USE / R / V / WEP", "Interact · Reload · Melee · Swap"),
            ]
            for i, (ctrl, desc) in enumerate(_touch_guide):
                col, row = i % 2, i // 2
                gx = LABEL_X + col * 380
                gy = _map_hdr_y + 32 + row * 48
                tag_rect = pygame.Rect(gx, gy, 152, 26)
                pygame.draw.rect(screen, _K.PLATE_HI, tag_rect)
                pygame.draw.rect(screen, _K.EDGE_HI, tag_rect, 1)
                ts = font_terminal_small.render(ctrl, True, _K.AMBER)
                screen.blit(ts, (tag_rect.centerx - ts.get_width() // 2, tag_rect.centery - ts.get_height() // 2))
                ds = font_terminal_small.render(desc, True, _K.TEXT)
                screen.blit(ds, (gx + 162, gy + 5))
        else:
            _draw_section_header("INPUT / CURSOR AIM", CONTENT_Y)
            _draw_hint("Aim follows your mouse pointer directly; no look sensitivity or inversion.", ROW_MOUSE_SENS_Y)
            _draw_hint("Gamepad: left stick moves, buttons act. FIRE stays on the mouse.", ROW_MOUSE_SENS_Y + 24)
            _draw_section_header("KEY BINDINGS", ROW_MOUSE_SENS_Y + 66)
            _binding_actions = [("move_up", "MOVE UP"), ("move_down", "MOVE DOWN"),
                                ("move_left", "MOVE LEFT"), ("move_right", "MOVE RIGHT"),
                                ("interact", "INTERACT"), ("reload", "RELOAD"),
                                ("sprint", "SPRINT"), ("advance", "ADVANCE"),
                                ("skip", "PAUSE / SKIP")]
            settings_binding_rects.clear()
            for i, (action, label) in enumerate(_binding_actions):
                col, row = i % 2, i // 2
                x = LABEL_X + col * 376
                y = ROW_MOUSE_SENS_Y + 103 + row * 41
                badge = pygame.Rect(x + 150, y, 118, 31)
                settings_binding_rects[action] = badge
                capturing = (binding_capture == action)
                pygame.draw.rect(screen, (52, 34, 12) if capturing else _K.PLATE_HI, badge)
                pygame.draw.rect(screen, _K.AMBER if capturing else _IDLE_EDGE, badge, 1)
                key_label = "PRESS A KEY..." if capturing else str((bindings or {}).get(action, "")).upper()
                text = font_terminal_small.render(key_label, True, _K.AMBER)
                screen.blit(text, (badge.centerx - text.get_width() // 2, badge.centery - text.get_height() // 2))
                screen.blit(font_terminal_small.render(label, True, _K.TEXT), (x, y + 8))
            reset_y = ROW_MOUSE_SENS_Y + 103 + 5 * 41
            settings_binding_reset_rect.update(LABEL_X, reset_y, 150, 31)
            pygame.draw.rect(screen, _K.PLATE_HI, settings_binding_reset_rect)
            pygame.draw.rect(screen, _IDLE_EDGE, settings_binding_reset_rect, 1)
            text = font_terminal_small.render("RESET DEFAULTS", True, _K.TEXT)
            screen.blit(text, (settings_binding_reset_rect.centerx - text.get_width() // 2,
                               settings_binding_reset_rect.centery - text.get_height() // 2))



    elif active_tab == 5:
        # ACCESSIBILITY (compact vertical rhythm so all 4 sections stay inside plate)
        _draw_section_header("MOTION", CONTENT_Y - 2)
        _draw_toggle("Reduced Motion", settings_reduced_motion_rect,
                     reduced_motion, ROW_REDUCED_MOTION_Y)
        _draw_hint("Disables screen shake and bright full-screen flashes.", ROW_REDUCED_MOTION_Y + 29)

        _draw_section_header("VISION", ROW_COLORBLIND_Y - 24)
        _draw_stepper("Colorblind Mode", settings_colorblind_left, settings_colorblind_right,
                      COLORBLIND_MODES[colorblind_mode] if colorblind_mode < len(COLORBLIND_MODES) else "OFF",
                      ROW_COLORBLIND_Y)
        _draw_hint("Adjusts UI colors for color vision deficiency.", ROW_COLORBLIND_Y + 29)

        _draw_section_header("RADIO", ROW_RADIO_SIZE_Y - 24)
        from ui import radio as _radio_ui
        _draw_stepper("Radio Text Size", settings_radio_size_left, settings_radio_size_right,
                      _radio_ui.SIZE_LABELS[_radio_ui.PREFS.get("radio_text_size", 1)],
                      ROW_RADIO_SIZE_Y)
        _draw_hint("Size of radio transmission text in missions.", ROW_RADIO_SIZE_Y + 29)
        _draw_toggle("Radio Speaker Names", settings_radio_names_rect,
                     _radio_ui.PREFS.get("radio_speaker_names", True), ROW_RADIO_NAMES_Y)
        _draw_hint("Callsign plate on radio transmissions.", ROW_RADIO_NAMES_Y + 29)

        _draw_section_header("COMFORT", ROW_COMFORT_Y)
        _draw_toggle("Flash Reduction", settings_flash_rect, flash_reduction, ROW_FLASH_Y)
        _draw_stepper("Shake Scale", settings_shake_left, settings_shake_right,
                      "%d%%" % shake_scale, ROW_SHAKE_Y)

    elif active_tab == 6:
        # CHAPTER / SCENE JUMP (SAVE-PROTECTED SANDBOX)
        settings_jump_group_rects.clear()
        settings_jump_item_rects.clear()

        bar_x = LABEL_X
        bar_w = SETTINGS_PANEL_X + SETTINGS_PANEL_W - 48 - LABEL_X
        banner = pygame.Rect(bar_x, CONTENT_Y + 2, bar_w, 32)
        if save_locked:
            pygame.draw.rect(screen, (36, 26, 12), banner)
            pygame.draw.rect(screen, _K.AMBER, banner, 1)
            b_txt = "SANDBOX ACTIVE - SAVE LOCKED (RETURN TO MAIN MENU TO RESUME SAVING)"
            b_col = _K.AMBER
        elif _total_jump_ok == 0:
            pygame.draw.rect(screen, (28, 23, 16), banner)
            pygame.draw.rect(screen, _IDLE_EDGE, banner, 1)
            b_txt = "COMPLETE MISSIONS TO UNLOCK JUMPS - SAVES PROTECTED WHEN JUMPING"
            b_col = (198, 168, 118)
        else:
            pygame.draw.rect(screen, (14, 30, 20), banner)
            pygame.draw.rect(screen, (82, 184, 114), banner, 1)
            b_txt = f"SAVE PROTECTED - {_total_jump_ok}/{_total_jump_items} JUMPS UNLOCKED"
            b_col = (146, 224, 168)
        b_surf = _K.font(11, "bold").render(b_txt, True, b_col)
        screen.blit(b_surf, (banner.centerx - b_surf.get_width() // 2,
                             banner.centery - b_surf.get_height() // 2))

        # Group filter pills across top (locked groups show a padlock icon)
        n_groups = len(SETTINGS_JUMP_GROUPS)
        gap = 8
        pill_w = (bar_w - gap * (n_groups - 1)) // max(1, n_groups)
        pill_y = CONTENT_Y + 44
        g_idx = max(0, min(int(jump_group), n_groups - 1))
        pill_font = _K.font(12, "bold")
        for gi, (g_label, _items) in enumerate(SETTINGS_JUMP_GROUPS):
            pr = pygame.Rect(bar_x + gi * (pill_w + gap), pill_y, pill_w, 30)
            settings_jump_group_rects.append(pr)
            active_g = (gi == g_idx)
            hov_g = pr.collidepoint(mouse)
            g_ok, g_tot = jump_group_progress(gi, _unlocked_set)
            g_locked = (g_ok == 0)
            if g_locked:
                bg = (26, 22, 18) if active_g else ((22, 19, 16) if hov_g else (16, 15, 14))
                edge = (116, 92, 62) if active_g else ((80, 68, 52) if hov_g else (48, 42, 36))
                tcol = (142, 128, 108) if (active_g or hov_g) else (98, 92, 84)
                gt = pill_font.render(g_label, True, tcol)
                total_w = gt.get_width() + 14
                tx = pr.centerx - total_w // 2
            else:
                bg = _HOT_BG if active_g else ((26, 22, 17) if hov_g else _K.PLATE_HI)
                edge = _K.AMBER if (active_g or hov_g) else _IDLE_EDGE
                tcol = _K.AMBER if active_g else (_K.TEXT if hov_g else _K.DIM)
                pill_text = f"{g_label} {g_ok}/{g_tot}" if g_ok < g_tot else g_label
                gt = pill_font.render(pill_text, True, tcol)
            pygame.draw.rect(screen, bg, pr)
            pygame.draw.rect(screen, edge, pr, 2 if active_g else 1)
            if g_locked:
                _draw_padlock(screen, tx + 4, pr.centery, tcol)
                screen.blit(gt, (tx + 14, pr.centery - gt.get_height() // 2))
            else:
                screen.blit(gt, (pr.centerx - gt.get_width() // 2,
                                 pr.centery - gt.get_height() // 2))

        # 2-column grid of touch-friendly scene jump buttons
        _, items = SETTINGS_JUMP_GROUPS[g_idx]
        col_gap = 16
        col_w = (bar_w - col_gap) // 2
        row_h = 52
        row_pitch = 58
        grid_y = pill_y + 42
        title_f_j = _K.font(13, "bold")
        sub_f_j = _K.font(11, "regular")
        tag_f_j = _K.font(11, "bold")
        for idx, (j_key, j_title, j_sub) in enumerate(items):
            col = idx % 2
            row = idx // 2
            jr = pygame.Rect(bar_x + col * (col_w + col_gap),
                             grid_y + row * row_pitch, col_w, row_h)
            settings_jump_item_rects.append((jr, j_key))
            req_key, req_label = jump_requirement(j_key)
            unlocked_item = (req_key in _unlocked_set)
            is_secret = (j_key == "m0")
            hov = jr.collidepoint(mouse)
            if unlocked_item:
                if is_secret:
                    sec_bg = (34, 24, 22) if hov else (24, 18, 17)
                    sec_edge = (206, 98, 76) if hov else (126, 68, 56)
                    pygame.draw.rect(screen, sec_bg, jr)
                    pygame.draw.rect(screen, sec_edge, jr, 1)
                    pygame.draw.rect(screen, (206, 98, 76) if hov else (150, 76, 62),
                                     (jr.x, jr.y, 3, jr.height))
                    screen.blit(title_f_j.render(j_title, True, (242, 178, 152) if hov else (218, 156, 134)),
                                (jr.x + 12, jr.y + 8))
                    screen.blit(sub_f_j.render(j_sub, True, (186, 152, 140) if hov else (140, 114, 106)),
                                (jr.x + 12, jr.y + 28))
                    tag = tag_f_j.render("ARCHIVE >", True, (236, 128, 102) if hov else (178, 96, 78))
                    screen.blit(tag, (jr.right - tag.get_width() - 12,
                                      jr.centery - tag.get_height() // 2))
                else:
                    pygame.draw.rect(screen, _HOT_BG if hov else _K.PLATE_HI, jr)
                    pygame.draw.rect(screen, _K.AMBER if hov else _IDLE_EDGE, jr, 1)
                    if hov:
                        pygame.draw.rect(screen, _K.AMBER, (jr.x, jr.y, 3, jr.height))
                    screen.blit(title_f_j.render(j_title, True, _K.AMBER if hov else _K.TEXT),
                                (jr.x + 12, jr.y + 8))
                    screen.blit(sub_f_j.render(j_sub, True, (186, 180, 168) if hov else _K.DIM),
                                (jr.x + 12, jr.y + 28))
                    tag = tag_f_j.render("JUMP >", True, _K.AMBER if hov else (140, 118, 84))
                    screen.blit(tag, (jr.right - tag.get_width() - 12,
                                      jr.centery - tag.get_height() // 2))
            else:
                disp_title = "[REDACTED] // ???" if is_secret else j_title
                disp_sub = "MANIFEST 114" if is_secret else j_sub
                pygame.draw.rect(screen, (20, 15, 15) if (is_secret and hov) else ((18, 16, 15) if hov else ((16, 13, 13) if is_secret else (14, 13, 12))), jr)
                pygame.draw.rect(screen, (108, 66, 58) if (is_secret and hov) else ((88, 66, 48) if hov else ((62, 42, 38) if is_secret else (44, 39, 34))), jr, 1)
                lock_col = (168, 108, 94) if (is_secret and hov) else ((150, 116, 82) if hov else ((122, 82, 74) if is_secret else (98, 88, 76)))
                t_col = (146, 112, 106) if (is_secret and hov) else ((124, 118, 110) if hov else ((114, 88, 84) if is_secret else (94, 90, 84)))
                s_col = (114, 86, 82) if (is_secret and hov) else ((96, 92, 86) if hov else ((88, 68, 64) if is_secret else (72, 68, 64)))
                screen.blit(title_f_j.render(disp_title, True, t_col), (jr.x + 12, jr.y + 8))
                screen.blit(sub_f_j.render(disp_sub, True, s_col), (jr.x + 12, jr.y + 28))
                tag = tag_f_j.render(f"BEAT {req_label}", True, lock_col)
                tag_x = jr.right - tag.get_width() - 12
                screen.blit(tag, (tag_x, jr.centery - tag.get_height() // 2))
                _draw_padlock(screen, tag_x - 10, jr.centery, lock_col)



    # Texture stays off labels and controls; no flickering/glitch effects here.
    if scanlines and not reduced_motion:
        screen.blit(_CRT_SCANLINES, (SETTINGS_PANEL_X, SETTINGS_PANEL_Y),
                    (0, 0, SETTINGS_PANEL_W, 10))

    line_y = SETTINGS_PANEL_Y + SETTINGS_PANEL_H - 100
    pygame.draw.line(screen, _K.EDGE, (LABEL_X, line_y),
                     (SETTINGS_PANEL_X + SETTINGS_PANEL_W - 48, line_y))
    status_col = _K.BAD if save_failed else _K.AMBER
    screen.blit(font_terminal_small.render(save_status, True, status_col), (LABEL_X, line_y + 10))
    shortcuts = font_terminal_small.render(_T("sys.tab_1_6_sections_ctrl_s_apply_es"), True, _K.DIM)
    screen.blit(shortcuts, (SETTINGS_PANEL_X + SETTINGS_PANEL_W - 48 - shortcuts.get_width(), line_y + 30))

    # Explicit, consistent command bar. Rectangles also work before first draw.
    for button, primary in ((settings_back_btn, False), (settings_apply_btn, True)):
        button.check_hover(mouse)
        _K.button(screen, button.rect, "APPLY / SAVE" if primary else "SAVE & BACK",
                  hot=button.is_hovered, primary=primary)

# ─────────────────────────────────────────────

# PAUSE / DEATH

# ─────────────────────────────────────────────

# Pause buttons moved down to make room for a proper title + mission status
# block. The original positions (280/340/400) left the pause menu as just a
# flat overlay with "PAUSED" text + 3 naked buttons - visually jarring next
# to the polished main menu and death screen.
#
# Layout (screen Y coordinates):
#   Panel:     y=70 to y=630 (560 tall)
#   Banner:    y=92
#   Title:     y=135 (Impact 80, bottom ~215)
#   Accent:    y=220
#   Op name:   y=235
#   Header:    y=265
#   Divider:   y=283
#   Status:    y=298, 324, 350, 376 (4 rows, bottom ~394)
#   Buttons:   y=410, 460, 510, 560 (4 buttons, 50px apart, bottom ~600)
#   Footer:    y=608
#
# 4 buttons: RESUME, SETTINGS, RESTART MISSION, QUIT TO MENU.
# SETTINGS was added so the user can adjust options mid-mission without
# quitting. The SETTINGS state returns to PAUSED (not MENU) when entered
# from the pause menu - see _settings_return_to in acaristan.py.

pause_buttons = [

    ModernButton(WIDTH // 2 - 150, 410, "RESUME"),

    ModernButton(WIDTH // 2 - 150, 460, "SETTINGS"),

    ModernButton(WIDTH // 2 - 150, 510, "RESTART MISSION"),

    ModernButton(WIDTH // 2 - 150, 560, "QUIT TO MENU"),

]

death_buttons = [

    ModernButton(WIDTH // 2 - 150, 330, "RESTART MISSION"),

    ModernButton(WIDTH // 2 - 150, 390, "QUIT TO MENU"),

]

# Darker overlay for the pause screen - 200 alpha makes the frozen gameplay
# recede more than the old 180, giving the panel better contrast.
#
# The custom arrow cursor is drawn AFTER this overlay (see acaristan.py's main
# loop). It carries its own drop shadow and black outline, so it stays legible
# over a 200 dim - no need to lighten the overlay for it.
_PAUSE_DIM_ALPHA = 200
_pause_overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)

_pause_overlay.fill((0, 0, 0, _PAUSE_DIM_ALPHA))

# Cached panel frame: border + corner ticks + classification banner + title +
# accent bar + footer. These never change during a pause session, so we build
# them once. Dynamic content (operation name, status block, buttons) is drawn
# on top each frame.
_pause_panel_w, _pause_panel_h = 560, 560

_pause_panel_x = (WIDTH - _pause_panel_w) // 2

_pause_panel_y = 70

_pause_panel_frame = pygame.Surface((_pause_panel_w, _pause_panel_h), pygame.SRCALPHA)

# Panel background - slightly lighter than the full-screen overlay so the
# panel reads as a distinct surface.
_pause_panel_frame.fill((8, 10, 14, 210))

# Orange border (2px) + inner dim border (1px) - matches the settings panel
# treatment in draw_settings().
pygame.draw.rect(_pause_panel_frame, C_ORANGE, _pause_panel_frame.get_rect(), 2)

pygame.draw.rect(_pause_panel_frame, (90, 50, 20), _pause_panel_frame.get_rect().inflate(-4, -4), 1)

# Corner ticks - matching the main menu _menu_overlay corner accent style.
for cx, cy in [(10, 10), (_pause_panel_w - 10, 10), (10, _pause_panel_h - 10), (_pause_panel_w - 10, _pause_panel_h - 10)]:

    dx = 1 if cx < _pause_panel_w // 2 else -1

    dy = 1 if cy < _pause_panel_h // 2 else -1

    pygame.draw.line(_pause_panel_frame, C_ORANGE, (cx, cy), (cx + dx * 16, cy), 2)

    pygame.draw.line(_pause_panel_frame, C_ORANGE, (cx, cy), (cx, cy + dy * 16), 2)

# Classification banner at top of panel - matches the main menu's banner.
_banner_y = 22

pygame.draw.line(_pause_panel_frame, C_ORANGE, (30, _banner_y), (_pause_panel_w - 30, _banner_y), 1)

pygame.draw.line(_pause_panel_frame, C_ORANGE, (30, _banner_y + 24), (_pause_panel_w - 30, _banner_y + 24), 1)

_banner_font = _K.font(11, "bold")

_banner_text = _banner_font.render(_T("sys.krapnet_terminal_operation_suspe"), True, C_ORANGE)

_pause_panel_frame.blit(_banner_text, ((_pause_panel_w - _banner_text.get_width()) // 2, _banner_y + 5))

# "PAUSED" title - Impact 80 with drop shadow, matching the main menu title.
# Panel-relative Y=65 → screen Y = _pause_panel_y + 65 = 135.
_title_y = 65

_title_shadow = font_title.render(_T("sys.paused"), True, (0, 0, 0))

_pause_panel_frame.blit(_title_shadow, ((_pause_panel_w - _title_shadow.get_width()) // 2 + 4, _title_y + 4))

_title_main = font_title.render(_T("sys.paused"), True, C_WHITE)

_pause_panel_frame.blit(_title_main, ((_pause_panel_w - _title_main.get_width()) // 2, _title_y))

# Orange accent bar under title - matches the main menu's accent bar.
_bar_y = _title_y + 88

pygame.draw.rect(_pause_panel_frame, C_ORANGE, ((_pause_panel_w - 200) // 2, _bar_y, 200, 3))

# Footer hint at bottom of panel.
_footer_font = _K.font(11, "regular")

_footer_text = _footer_font.render(_T("sys.esc_resume_f11_toggle_fullscreen"), True, (100, 100, 100))

_pause_panel_frame.blit(_footer_text, ((_pause_panel_w - _footer_text.get_width()) // 2, _pause_panel_h - 22))

# Small status-block font (reused for the dynamic rows).
_pause_stat_label_font = _K.font(12, "bold")

_pause_stat_value_font = _K.font(18, "bold")


def _format_elapsed(seconds):
    """mm:ss for the elapsed-time stat."""
    m = int(seconds) // 60
    s = int(seconds) % 60
    return f"{m:02d}:{s:02d}"


def draw_pause_menu():
    """Draw the pause overlay + framed panel + mission status + buttons.

    Redesigned from the original 3-line placeholder (flat overlay + "PAUSED"
    text + naked buttons) to match the main menu's visual language: framed
    panel with corner ticks, classification banner, Impact title with drop
    shadow + orange accent bar, operation subtitle, live mission status
    block (elapsed time / hostiles / accuracy / ammo), and the same
    ModernButton style used everywhere else.
    """

    screen.blit(_pause_overlay, (0, 0))

    screen.blit(_pause_panel_frame, (_pause_panel_x, _pause_panel_y))

    # ── Operation subtitle (dynamic - depends on current mission) ──
    op_name = _mission_meta.operation_name(STATE)

    op_surf = font_terminal.render(op_name, True, C_TERMINAL)

    screen.blit(op_surf, (WIDTH // 2 - op_surf.get_width() // 2, _pause_panel_y + 165))

    # ── Mission status header ──
    header_surf = _pause_stat_label_font.render(_T("sys.mission_status"), True, C_ORANGE)

    screen.blit(header_surf, (WIDTH // 2 - header_surf.get_width() // 2, _pause_panel_y + 195))

    # Thin divider under the header.
    pygame.draw.line(screen, (90, 50, 20),

                     (WIDTH // 2 - 120, _pause_panel_y + 213),

                     (WIDTH // 2 + 120, _pause_panel_y + 213), 1)

    # ── Status rows ──
    # Compute live values from STATE. Everything degrades gracefully to
    # "-" if the mission hasn't started yet or STATE doesn't have the field.
    try:

        end_t = getattr(STATE, "mission_end_time", 0) or _now_ms()

        start_t = getattr(STATE, "mission_start_time", 0) or end_t

        elapsed = max(0, (end_t - start_t) // 1000)

        elapsed_str = _format_elapsed(elapsed)

    except Exception:

        elapsed_str = "--:--"

    hostiles = getattr(STATE, "hostiles_killed", 0)

    shots_fired = getattr(STATE, "shots_fired", 0)

    shots_hit = getattr(STATE, "shots_hit", 0)

    accuracy = int((shots_hit / shots_fired) * 100) if shots_fired > 0 else 0

    ammo_label = "AMMO"
    ammo_in_mag = getattr(STATE, "ammo_in_mag", 0)
    mag_size = getattr(STATE, "mag_size", 0)
    spare_mags = getattr(STATE, "spare_mags", 0)
    _w3d = getattr(STATE, "_hud3d_weapon", None)
    if _w3d and len(_w3d) == 5 and abs(_now_ms() - _w3d[4]) < 2500:
        _wlbl, ammo_in_mag, mag_size, spare_mags, _ = _w3d
        if _wlbl:
            ammo_label = f"AMMO ({_wlbl})"

    # Two cleanly inset columns inside the pause frame (never overflow borders)
    stat_box = pygame.Rect(_pause_panel_x + 34, _pause_panel_y + 220, _pause_panel_w - 68, 114)
    pygame.draw.rect(screen, (14, 17, 22), stat_box)
    pygame.draw.rect(screen, (52, 40, 26), stat_box, 1)
    col_label_x = stat_box.x + 18
    col_value_x = stat_box.right - 18

    rows = [
        ("ELAPSED", elapsed_str),
        ("HOSTILES NEUTRALIZED", str(hostiles)),
        ("ACCURACY", f"{accuracy}%  ({shots_hit}/{shots_fired})"),
        (ammo_label, f"{ammo_in_mag}/{mag_size}  +{spare_mags} mags"),
    ]

    row_y = stat_box.y + 10
    for idx, (label, value) in enumerate(rows):
        lbl_surf = _pause_stat_label_font.render(label, True, C_GREY)
        val_surf = _pause_stat_value_font.render(value, True, C_WHITE)
        screen.blit(lbl_surf, (col_label_x, row_y))
        val_left = col_value_x - val_surf.get_width()
        screen.blit(val_surf, (val_left, row_y))
        # Subtle leader rule between label and right-aligned value
        rule_x0 = col_label_x + lbl_surf.get_width() + 10
        rule_x1 = val_left - 10
        if rule_x1 > rule_x0 + 12:
            pygame.draw.line(screen, (38, 34, 30), (rule_x0, row_y + 12), (rule_x1, row_y + 12), 1)
        row_y += 24

    # ── Buttons ──
    for btn in pause_buttons:

        btn.check_hover(get_scaled_mouse())

        btn.draw(screen)

_death_animation_start = 0

_death_particles = []

_death_font = _K.font(75, "display")

_death_sub_font = _K.font(22, "bold")

_death_flavor_font = _K.font(16, "regular")

_server_title_font = _K.font(45, "display")

def reset_death_animation():

    global _death_animation_start, _death_particles

    _death_animation_start = 0

    _death_particles = []

    # The Black Ledger custom screen temporarily lays these shared buttons out
    # side-by-side. Always restore the generic death-screen layout on reset so
    # Mission 1 / Mission 2 death screens cannot inherit M3-specific positions.
    for i, btn in enumerate(death_buttons):
        btn.x = WIDTH // 2 - 150
        btn.y = 330 + i * 60
        btn.rect.x = btn.x
        btn.rect.y = HEIGHT + 200  # not clickable before the first reveal frame
        btn.rect.size = (btn.width, btn.height)
        btn.is_hovered = False
        btn.is_selected = False


def draw_death_screen():
    """Dispatch known missions to their own terminal; preserve neutral modes."""
    global _death_animation_start
    # lazy: presentation is loaded after the ui facade has finished importing.
    from ui import mission_failed
    if _mission_meta.mission_key(STATE) in mission_failed.PROFILES:
        if _death_animation_start == 0:
            _death_animation_start = max(1, _now_ms())
        mission_failed.draw(screen, STATE, death_buttons,
                            max(0, _now_ms() - _death_animation_start),
                            _now_ms(), get_scaled_mouse())
        return
    _draw_generic_death_screen()


def _draw_generic_death_screen():

    global _death_animation_start, _death_particles

    if _death_animation_start == 0:

        _death_animation_start = _now_ms()

        for _ in range(150):

            _death_particles.append({

                'x': _rng_legacy.randint(0, WIDTH),

                'y': _rng_legacy.randint(0, HEIGHT),

                'r': _rng_legacy.randint(2, 7),

                'a': _rng_legacy.randint(60, 160),

                'vy': _rng_legacy.uniform(0.1, 0.4)

            })

    elapsed = _now_ms() - _death_animation_start

    dark_alpha = min(180, int(elapsed * 0.15))

    overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)

    overlay.fill((10, 5, 5, dark_alpha))

    screen.blit(overlay, (0, 0))

    beat_cycle = elapsed % 1200

    if beat_cycle < 200:

        beat_intensity = 1.0 - (beat_cycle / 200.0)

    else:

        beat_intensity = 0.0

    vig_alpha = int(100 * beat_intensity) + 30

    vig = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)

    for i in range(0, WIDTH, 3):

        a = max(0, vig_alpha - int(vig_alpha * i / WIDTH * 1.2))

        if a > 0:

            pygame.draw.rect(vig, (120, 0, 0, a), (i, i, WIDTH - i * 2, HEIGHT - i * 2), 3)

    screen.blit(vig, (0, 0))

    for p in _death_particles:

        p['y'] += p['vy']

        pygame.draw.circle(screen, (80, 5, 5, p['a']), (int(p['x']), int(p['y'])), p['r'])

    if elapsed < 400:

        flash_alpha = max(0, 255 - int(elapsed * 1.2))

        flash = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)

        if elapsed < 100:

            flash_color = (255, 220, 220, flash_alpha)

        else:

            flash_color = (150, 10, 10, flash_alpha)

        flash.fill(flash_color)

        screen.blit(flash, (0, 0))

    if elapsed > 600:

        text_alpha = min(255, (elapsed - 600) * 2)

        offset_x, offset_y = 0, 0

        if elapsed < 700:

            offset_x = _rng_legacy.randint(-8, 8)

            offset_y = _rng_legacy.randint(-4, 4)

        shadow_surf = _death_font.render(_T("sys.mission_failed"), True, (0, 0, 0))

        shadow_surf.set_alpha(text_alpha)

        title_y = HEIGHT // 2 - 140

        screen.blit(shadow_surf, (WIDTH // 2 - shadow_surf.get_width() // 2 + 4 + offset_x, title_y + 4 + offset_y))

        text_surf = _death_font.render(_T("sys.mission_failed"), True, (210, 30, 30))

        text_surf.set_alpha(text_alpha)

        screen.blit(text_surf, (WIDTH // 2 - text_surf.get_width() // 2 + offset_x, title_y + offset_y))

    if elapsed > 1000:

        sub_alpha = min(255, (elapsed - 1000) * 2)

        # Per-mission copy lives in core/mission_meta.py (neutral fallback
        # for unknown modes - never Mission 1's BLACK NOTEBOOK by default).
        sub_text, flavor_text = _mission_meta.fail_text(STATE)

        sub = _death_sub_font.render(sub_text, True, (180, 180, 180))

        sub.set_alpha(sub_alpha)

        screen.blit(sub, (WIDTH // 2 - sub.get_width() // 2, HEIGHT // 2 - 60))

        flavor = _death_flavor_font.render(flavor_text, True, (120, 120, 120))

        flavor.set_alpha(sub_alpha)

        screen.blit(flavor, (WIDTH // 2 - flavor.get_width() // 2, HEIGHT // 2 - 30))

    if elapsed > 1150:

        panel_alpha = min(230, int((elapsed - 1150) * 0.35))

        try:

            from missions import walking_sim

            civilians_helped = sum(1 for n in walking_sim.walk_npcs if n.get("has_given"))

            rations_used = max(0, 2 - int(walking_sim.player_rations))

        except Exception:

            civilians_helped = 0

            rations_used = 0

        end_t = STATE.mission_end_time or _now_ms()

        start_t = STATE.mission_start_time or end_t

        elapsed_sec = max(0, (end_t - start_t) // 1000)

        accuracy = int((STATE.shots_hit / STATE.shots_fired) * 100) if STATE.shots_fired > 0 else 0

        if getattr(STATE, "active_mission", "MISSION1") == "MISSION2":

            evidence_found = 0

            try:

                evidence_found = sum(1 for item in getattr(STATE, "mission2_evidence", []) if item.get("done"))

            except Exception:

                evidence_found = 0

            stats = [

                ("KILLS", str(STATE.hostiles_killed)),

                ("SHOTS FIRED", str(STATE.shots_fired)),

                ("ACCURACY", f"{accuracy}%"),

                ("TOTAL TIME", f"{elapsed_sec // 60:02d}:{elapsed_sec % 60:02d}"),

                ("EVIDENCE FOUND", f"{evidence_found}/3"),

                ("COMMS", "OFFLINE" if getattr(STATE, "mission2_comms_cut", False) else "VASILE"),

            ]

        else:

            stats = [

                ("KILLS", str(STATE.hostiles_killed)),

                ("SHOTS FIRED", str(STATE.shots_fired)),

                ("ACCURACY", f"{accuracy}%"),

                ("TOTAL TIME", f"{elapsed_sec // 60:02d}:{elapsed_sec % 60:02d}"),

                ("CIVILIANS HELPED", str(civilians_helped)),

                ("RATIONS USED", str(rations_used)),

            ]

        panel_w, panel_h = 520, 104

        panel_x = WIDTH // 2 - panel_w // 2

        panel_y = HEIGHT // 2 + 16

        panel = pygame.Surface((panel_w, panel_h), pygame.SRCALPHA)

        panel.fill((8, 8, 12, panel_alpha))

        pygame.draw.rect(panel, (120, 35, 35, min(160, panel_alpha)), panel.get_rect(), 1)

        pygame.draw.rect(panel, (170, 35, 35, min(200, panel_alpha)), (0, 0, 4, panel_h))

        screen.blit(panel, (panel_x, panel_y))

        for i, (label, value) in enumerate(stats):

            col = i % 3

            row = i // 3

            sx = panel_x + 24 + col * 165

            sy = panel_y + 16 + row * 42

            lbl = font_terminal_small.render(label, True, (135, 80, 80))

            val = _death_sub_font.render(value, True, (220, 210, 205))

            lbl.set_alpha(panel_alpha)

            val.set_alpha(panel_alpha)

            screen.blit(lbl, (sx, sy))

            screen.blit(val, (sx, sy + 15))

    if elapsed > 600 and _rng_legacy.random() > 0.92:

        glitch_y = _rng_legacy.randint(0, HEIGHT)

        glitch_h = _rng_legacy.randint(2, 8)

        glitch_surf = pygame.Surface((WIDTH, glitch_h), pygame.SRCALPHA)

        glitch_surf.fill((255, 255, 255, 40))

        screen.blit(glitch_surf, (_rng_legacy.randint(-10, 10), glitch_y))

    if elapsed > 1500:

        btn_progress = min(1.0, (elapsed - 1500) / 600.0)

        ease = 1 - (1 - btn_progress) ** 3

        for i, btn in enumerate(death_buttons):

            # Generic death screen is always centered. Black Ledger uses the
            # same button objects with a different layout, so reset X here too.
            btn.x = WIDTH // 2 - 150
            btn.rect.x = btn.x

            target_y = HEIGHT // 2 + 150 + i * 60

            start_y = target_y + 40

            current_y = start_y + (target_y - start_y) * ease

            btn.y = int(current_y)

            btn.rect.y = btn.y

            btn.check_hover(get_scaled_mouse())

            btn.draw(screen)

def draw_black_ledger_death_screen():
    """Persistent custom death screen for Mission 3's Black Ledger easter egg.

    Unlike the generic death screen, this is intentionally static/readable:
    a sealed black-site dossier with the normal Restart Mission / Quit to Menu
    buttons below it.
    """
    global _death_animation_start

    if _death_animation_start == 0:
        _death_animation_start = _now_ms()

    elapsed = _now_ms() - _death_animation_start

    # Full black-site background.
    screen.fill((5, 4, 4))

    # Very subtle red surveillance wash.
    wash = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    pulse = int(18 + 8 * math.sin(_now_ms() * 0.0025))
    wash.fill((70, 0, 0, pulse))
    screen.blit(wash, (0, 0))

    # Slow, sparse scanlines/noise - static screen, not chaos.
    for y in range(0, HEIGHT, 4):
        pygame.draw.line(screen, (18, 12, 12), (0, y), (WIDTH, y), 1)
    rng = random.Random(91414 + _now_ms() // 250)
    for _ in range(70):
        x = rng.randint(0, WIDTH - 1)
        y = rng.randint(0, HEIGHT - 1)
        a = rng.randint(12, 38)
        screen.set_at((x, y), (min(255, 30 + a), min(255, 22 + a // 2), min(255, 20 + a // 2)))

    # Main dossier card (widened cleanly so fields, mugshot, stamp, and footer never collide)
    card_w, card_h = 780, 468
    card_x = WIDTH // 2 - card_w // 2
    card_y = 44
    shadow = pygame.Surface((card_w + 24, card_h + 24), pygame.SRCALPHA)
    shadow.fill((0, 0, 0, 160))
    screen.blit(shadow, (card_x + 10, card_y + 12))

    card = pygame.Rect(card_x, card_y, card_w, card_h)
    pygame.draw.rect(screen, (174, 149, 108), card, border_radius=3)
    pygame.draw.rect(screen, (38, 12, 10), card, 4, border_radius=3)
    pygame.draw.rect(screen, (110, 30, 24), card.inflate(-10, -10), 1, border_radius=2)

    # Header.
    title = font_title.render(_T("sys.black_ledger"), True, (36, 10, 8))
    screen.blit(title, (card.centerx - title.get_width() // 2, card_y + 18))
    sub = font_terminal.render(_T("sys.incident_sealed_entry_014"), True, (96, 22, 18))
    screen.blit(sub, (card.centerx - sub.get_width() // 2, card_y + 94))

    pygame.draw.line(screen, (70, 28, 22), (card_x + 36, card_y + 128), (card.right - 36, card_y + 128), 2)

    # Left side: entry data (clean column clear of mugshot + subtle ledger rules).
    rows = [
        ("SUBJECT", "BIRIBEL"),
        ("STATUS", "COUNTED"),
        ("CAUSE", "INMATE 000 CONTACT"),
        ("REGISTER", "NONCOMBATANT LEDGER"),
        ("CAMERA", "CAM-13 / SIGNAL LOST"),
        ("RESPONSE", "AUTOMATED RECORD SEAL"),
    ]
    mug_w, mug_h = 186, 198
    mug = pygame.Rect(card.right - mug_w - 38, card_y + 148, mug_w, mug_h)
    row_x = card_x + 40
    row_y = card_y + 150
    val_x = row_x + 126
    for i, (label, value) in enumerate(rows):
        y = row_y + i * 40
        lbl = font_terminal_small.render(label, True, (82, 48, 36))
        val_col = (132, 12, 12) if value in ("COUNTED", "BIRIBEL") else (38, 20, 15)
        val = font_terminal.render(value, True, val_col)
        screen.blit(lbl, (row_x, y + 2))
        screen.blit(val, (val_x, y - 3))
        pygame.draw.line(screen, (144, 120, 86), (row_x, y + 28), (mug.left - 24, y + 28), 1)

    # Right side: mugshot/silhouette block.
    pygame.draw.rect(screen, (28, 22, 19), mug)
    pygame.draw.rect(screen, (84, 54, 40), mug, 2)
    for yy in range(mug.top + 18, mug.bottom - 12, 26):
        pygame.draw.line(screen, (52, 42, 36), (mug.left + 12, yy), (mug.right - 12, yy), 1)
    pygame.draw.ellipse(screen, (4, 4, 4), (mug.centerx - 58, mug.bottom - 66, 116, 38))
    pygame.draw.rect(screen, (6, 6, 6), (mug.centerx - 38, mug.top + 82, 76, 86), border_radius=18)
    pygame.draw.circle(screen, (7, 7, 7), (mug.centerx, mug.top + 70), 30)
    pygame.draw.rect(screen, (152, 84, 34), (mug.centerx - 38, mug.top + 132, 76, 25), border_radius=3)
    zero = font_terminal.render(_T("sys.000"), True, (236, 172, 82))
    screen.blit(zero, (mug.centerx - zero.get_width() // 2, mug.top + 130))
    cap = font_terminal_small.render(_T("sys.inmate_000"), True, (92, 62, 46))
    screen.blit(cap, (mug.centerx - cap.get_width() // 2, mug.bottom + 6))

    # Crisp red stamp placed across bottom of mugshot — zero overlap with rows or warning footer.
    stamp = pygame.Surface((220, 68), pygame.SRCALPHA)
    pygame.draw.rect(stamp, (125, 0, 0, 42), (0, 0, 220, 68), border_radius=4)
    pygame.draw.rect(stamp, (146, 10, 10, 225), (6, 6, 208, 56), 5, border_radius=4)
    stxt = font_title.render(_T("sys.counted"), True, (150, 8, 8))
    stxt = pygame.transform.smoothscale(stxt, (186, 42))
    stamp.blit(stxt, (17, 13))
    stamp = pygame.transform.rotate(stamp, -7)
    screen.blit(stamp, (mug.centerx - stamp.get_width() // 2 - 4, mug.bottom - 18))

    # Warning footer on the card (cleanly separated below all fields & stamp).
    pygame.draw.line(screen, (132, 106, 76), (card_x + 36, card.bottom - 44), (card.right - 36, card.bottom - 44), 1)
    warn = font_terminal_small.render(_T("sys.the_ledger_does_not_forget_who_f"), True, (84, 20, 16))
    screen.blit(warn, (card.centerx - warn.get_width() // 2, card.bottom - 31))

    # Screen title/footer outside the card.
    footer = font_terminal_small.render(_T("sys.mission_3_the_vostral_black_ledg"), True, (100, 60, 54))
    screen.blit(footer, (WIDTH // 2 - footer.get_width() // 2, HEIGHT - 36))

    # Buttons fade in quickly and then remain static.
    btn_alpha_ready = elapsed > 350
    for i, btn in enumerate(death_buttons):
        btn.y = HEIGHT - 150 + i * 58
        btn.rect.y = btn.y
        btn.check_hover(get_scaled_mouse())
        if btn_alpha_ready:
            btn.draw(screen)
        else:
            ghost = font_terminal.render(btn.text, True, (80, 45, 45))
            screen.blit(ghost, (btn.x + btn.width // 2 - ghost.get_width() // 2, btn.y + 13))

def _black_ledger_death_button_progress():
    """0..1 reveal progress for Black Ledger death controls."""
    global _death_animation_start
    if _death_animation_start == 0:
        _death_animation_start = _now_ms()
    elapsed = _now_ms() - _death_animation_start
    # Let the Ledger verdict breathe before controls appear.
    delay = 850
    duration = 900
    p = max(0.0, min(1.0, (elapsed - delay) / duration))
    # Smoothstep easing.
    return p * p * (3.0 - 2.0 * p)


def black_ledger_death_buttons_ready():
    """True once the Black Ledger death controls are visually usable."""
    return _black_ledger_death_button_progress() >= 0.92


def draw_black_ledger_death_buttons():
    """Draw only the interactive controls for the Black Ledger death screen.

    They now fade/slide in after the verdict instead of popping into existence.
    This keeps the final Ledger frame feeling like a death screen first and an
    options menu second.
    """
    progress = _black_ledger_death_button_progress()
    if progress <= 0.01:
        # Keep button rects away from the mouse while invisible.
        for btn in death_buttons:
            btn.rect.y = HEIGHT + 200
            btn.is_hovered = False
        return

    alpha = int(225 * progress)
    slide = int((1.0 - progress) * 34)

    controls = pygame.Surface((WIDTH, 112), pygame.SRCALPHA)

    # Bottom shelf fades in softly from black, not as a hard new UI panel.
    shelf_h = 92
    shelf = pygame.Surface((WIDTH, shelf_h), pygame.SRCALPHA)
    shelf.fill((0, 0, 0, int(142 * progress)))
    pygame.draw.line(shelf, (105, 34, 28, int(130 * progress)), (0, 0), (WIDTH, 0), 1)
    controls.blit(shelf, (0, 18 + slide // 2))

    prompt_alpha = int(160 * progress)
    prompt = font_terminal_small.render(
        _T("sys.death_record_complete"), True, (135, 82, 74)
    )
    prompt.set_alpha(prompt_alpha)
    controls.blit(prompt, (WIDTH // 2 - prompt.get_width() // 2, 10 + slide // 2))

    # Place the two existing death buttons side-by-side under the death verdict.
    positions = [
        (WIDTH // 2 - 320, 54 + slide),
        (WIDTH // 2 + 20, 54 + slide),
    ]

    ready_for_hover = progress >= 0.84
    mp = get_scaled_mouse()
    # Convert mouse into the local controls surface coordinate.
    local_mp = (mp[0], mp[1] - (HEIGHT - controls.get_height()))

    for btn, (x, y) in zip(death_buttons, positions):
        btn.x = int(x)
        btn.y = int(y)
        btn.rect.x = btn.x
        # Actual screen-space rect must include the controls surface offset.
        btn.rect.y = int(HEIGHT - controls.get_height() + btn.y)

        if ready_for_hover:
            # Temporarily test hover against local surface coordinates.
            old_rect_y = btn.rect.y
            btn.rect.y = btn.y
            btn.check_hover(local_mp)
            btn.rect.y = old_rect_y
        else:
            btn.is_hovered = False

        # Draw to local surface with local y, then restore screen-space rect.
        old_rect_y = btn.rect.y
        btn.rect.y = btn.y
        btn.draw(controls)
        btn.rect.y = old_rect_y

    controls.set_alpha(alpha)
    screen.blit(controls, (0, HEIGHT - controls.get_height()))
