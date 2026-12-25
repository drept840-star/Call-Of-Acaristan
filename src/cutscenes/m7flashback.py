"""Mission 7 ending-choice flashback convergence film (Duty & Revenge).

Plays right after the player locks a channel on the KR-7 Field Receiver
(``missions/m7/choice.py``):

1. **Carrier lock-in** (0..2600 ms): receiver oscilloscope locks onto
   Channel 1 (141.20 / ANSWER VASILE -> Duty) or Channel 2 (141.80 /
   MEET VASILE ALONE -> Revenge).
2. **Accelerating flashback cascade** (2600..19100 ms): 7 memory cards
   (M1 -> M7) enter at a readable, gradually accelerating tempo, each
   pairing a real 3D frame from that mission with a slammed stamp of the
   player's actual choice and a route-framed memory echo line.
3. **Flashbacks all together** (19100..24800 ms): all 7 memory panels fly
   in simultaneously into a full-screen mosaic around the locked channel
   core, hold together while glowing signal traces / red evidence string
   connect every chapter, then spiral inward and collide at the center.
4. **Impact flash & real 3D M8 glimpse** (24800..26900 ms): convergence
   flash into a steady push-in on the real 3D M8 destination shot
   (Retardovici's lit Mansion gates for Duty; Vasile on the Route 12
   catwalk at dawn for Revenge).
5. **Final route lock-in card** (26900..31800 ms): ``HEAD OF STATE`` (Duty)
   or ``OLD FRIENDS`` (Revenge) over the darkened 3D vista with the
   player's campaign record pills.

Performance contract: ``prepare(route)`` pre-captures all 7+1 3D frames
and pre-bakes every static/card/stamp/backdrop surface BEFORE the cutscene
clock starts, so every runtime frame blits cached opaque surfaces with
zero per-frame smoothscale or full-screen SRCALPHA allocations.

Pure cutscene module: zero ``missions.*`` imports.
"""
import importlib
import math
import os
import random

import pygame

from core.config import HEIGHT, SCENE_BOT, SCENE_TOP, WIDTH
from core.cutscene_registry import scene_renderer as _scene_renderer
from core.save_system import get_campaign_choices as _get_campaign_choices
from core.state import STATE
from ui import kit as _kit
from ui import pixfont as _pixfont
from ui import radio as _radio

# ── named timing constants (ms) ────────────────────────────────────────────
PHASE_LOCK_MS = 2600
BEAT_DURS_MS = (2650, 2500, 2400, 2400, 2300, 2150, 2100)       # 7 beats = 16500 ms
CASCADE_START_MS = PHASE_LOCK_MS                                # 2600
CASCADE_END_MS = CASCADE_START_MS + sum(BEAT_DURS_MS)           # 19100
COLLAGE_ASSEMBLE_MS = 1800                                      # 19100..20900
COLLAGE_PULSE_MS = 2650                                         # 20900..23550
COLLAGE_IMPLODE_MS = 1250                                       # 23550..24800
COLLAGE_PULSE_START_MS = CASCADE_END_MS + COLLAGE_ASSEMBLE_MS   # 20900
COLLAGE_IMPLODE_START_MS = COLLAGE_PULSE_START_MS + COLLAGE_PULSE_MS  # 23550
COLLAGE_END_MS = COLLAGE_IMPLODE_START_MS + COLLAGE_IMPLODE_MS  # 24800
IMPACT_FLASH_MS = 350                                           # 24800..25150
GLIMPSE_MS = 1750                                               # 25150..26900
GLIMPSE_START_MS = COLLAGE_END_MS + IMPACT_FLASH_MS             # 25150
REVEAL_START_MS = GLIMPSE_START_MS + GLIMPSE_MS                 # 26900
TOTAL_MS = 31800                                                # 26900..31800
FADE_OUT_MS = 650

STAMP_DELAY_MS = 320
STAMP_SLAM_MS = 220


def _build_beat_windows():
    out = []
    cur = CASCADE_START_MS
    for dur in BEAT_DURS_MS:
        out.append((cur, cur + dur))
        cur += dur
    return tuple(out)


BEAT_WINDOWS = _build_beat_windows()

# Thumbnail capture dimensions (cropped from active film band 1000x540)
SOLO_W, SOLO_H = 640, 346
SOLO_PAN_W, SOLO_PAN_H = 688, 372       # pre-scaled 1.075x buffer for zero-cost Ken Burns drift
DEST_PAN_W, DEST_PAN_H = 1090, 763      # pre-scaled 1.09x buffer for zero-cost Phase 4 drift

# 7-panel "all together" mosaic rects on 1000x700 canvas (zero overlap!)
COLLAGE_SLOTS = (
    (pygame.Rect(38, 28, 280, 162), -360, -240),     # M1 top-left
    (pygame.Rect(360, 20, 280, 162), 0, -260),       # M2 top-center
    (pygame.Rect(682, 28, 280, 162), 360, -240),     # M3 top-right
    (pygame.Rect(24, 256, 274, 162), -380, 10),      # M4 mid-left
    (pygame.Rect(702, 256, 274, 162), 380, 10),      # M5 mid-right
    (pygame.Rect(114, 492, 322, 174), -320, 260),    # M6 bottom-left
    (pygame.Rect(564, 492, 322, 174), 320, 260),     # M7 bottom-right
)
CORE_RECT = pygame.Rect(330, 236, 340, 206)

# Chronological chain order for connecting threads in Phase 3B
CHAIN_EDGES = ((0, 1), (1, 2), (2, 4), (4, 6), (6, 5), (5, 3))

# ── route visual themes ────────────────────────────────────────────────────
THEMES = {
    "duty": {
        "route": "duty",
        "channel_num": "1",
        "freq": 141.20,
        "freq_str": "141.20",
        "channel_action": "ANSWER VASILE",
        "op_title": "HEAD OF STATE",
        "route_label": "ROUTE: DUTY",
        "subline": "THE MANSION TONIGHT  //  VASILE'S CHANNEL LOCKED",
        "core_tagline": "ORDER HAS A PRICE",
        "caller": "VASILE",
        "partner": "VASILE",
        "bg": (7, 11, 18),
        "bg_hi": (14, 24, 38),
        "accent": (88, 176, 242),
        "accent_bright": (164, 224, 255),
        "accent_dim": (36, 72, 108),
        "secondary": (236, 178, 86),
        "thread": (96, 188, 246),
        "flash": (212, 238, 255),
        "stamp_bg": (18, 34, 52),
        "ink": (234, 242, 250),
        "muted": (132, 152, 174),
    },
    "revenge": {
        "route": "revenge",
        "channel_num": "2",
        "freq": 141.80,
        "freq_str": "141.80",
        "channel_action": "MEET VASILE ALONE",
        "op_title": "OLD FRIENDS",
        "route_label": "ROUTE: REVENGE",
        "subline": "ROUTE 12 AT DAWN  //  NO ONE LEFT TO ANSWER TO",
        "core_tagline": "FOUR NAMES UNPAID",
        "caller": "MARU",
        "partner": "BODI",
        "bg": (14, 8, 8),
        "bg_hi": (30, 14, 13),
        "accent": (232, 76, 62),
        "accent_bright": (255, 166, 128),
        "accent_dim": (106, 32, 28),
        "secondary": (244, 174, 78),
        "thread": (222, 62, 52),
        "flash": (255, 224, 204),
        "stamp_bg": (46, 16, 16),
        "ink": (248, 236, 228),
        "muted": (172, 142, 134),
    },
}

# Scene capture specs per mission per route:
# (scene_id, sample_t_ms, preload_module, direct_call_or_None)
_CAPTURE_SPECS = {
    "duty": (
        ("van_handoff_weapon", 2200, "cutscenes.van3d", None),
        ("route12_checkpoint", 1500, "cutscenes.m2route12_3d", None),
        ("m3_end_cut", 1800, "cutscenes.m3ending3d", ("draw_scene", "m3_end_cut")),
        ("m4_roof_dawn", 2000, "cutscenes.m4aftermath3d", ("draw_scene", "m4_roof_dawn")),
        ("m5_retardovici_tv", 1600, "cutscenes.m5martial3d", None),
        ("m6_radio_vasile", 1800, "cutscenes.m6films", None),
        ("m7_burn_tractor", 2200, "cutscenes.m7films", ("burn_tractor", None)),
    ),
    "revenge": (
        ("van_handoff_weapon", 2200, "cutscenes.van3d", None),
        ("route12_aftermath", 1800, "cutscenes.m2route12_3d", None),
        ("interrogation_room", 1600, "cutscenes.m3intro3d", None),
        ("m4_maru_silhouette", 1600, "cutscenes.m4aftermath3d", ("draw_scene", "m4_maru_silhouette")),
        ("m5_ucilev_reveal", 1800, "cutscenes.m5ending3d", None),
        ("m6_boxcar_notebook", 2200, "cutscenes.m6films", None),
        ("m7_burn_face", 1800, "cutscenes.m7films", ("burn_face", None)),
    ),
}

# Real 3D M8 destination preview frame per route:
# (module_name, fn_name, sample_t_ms, is_full_frame)
_DEST_SPECS = {
    "duty": ("cutscenes.m8dutyfilms", "approach_gate", 2000, True),
    "revenge": ("missions.m8.revenge.intro3d", "road_ahead", 0, True),
}

_CHAPTER_META = (
    ("m1", "DAY 00", "MISSION 01", "BLACK NOTEBOOK", "VASILE"),
    ("m2", "DAY 01", "MISSION 02", "ROUTE 12", "BIRIBEL"),
    ("m3", "DAY 04", "MISSION 03", "THE VOSTRAL", "BALACEANU"),
    ("m4", "DAY 06", "MISSION 04", "THE AFTERMATH", "MARU"),
    ("m5", "DAY 08", "MISSION 05", "MARTIAL LAW", "UCILEV"),
    ("m6", "DAY 10", "MISSION 06", "WHITEOUT", "VOLKOV"),
    ("m7", "DAY 11", "MISSION 07", "FALLOW GROUND", "BODI"),
)

# ── module caches (all zero-allocation during draw!) ───────────────────────
_SNAP_CACHE = {}       # (route, idx) -> (solo_surf, solo_pan_surf, ghost_surf)
_GLIMPSE_CACHE = {}    # route -> (dest_1000x700, dest_pan_surf, dest_reveal_bg)
_SCRATCH = []          # reusable (WIDTH, HEIGHT) capture surface
_FLASH_VEIL = []       # reusable opaque (WIDTH, HEIGHT) flash surface
_STATIC_CACHE = {}     # bg, combined overlay, lock chassis, progress strips
_RUN_CACHE = {}        # route -> prepared run dict (cards, pills, baked tiles/stamps/echoes)


def clear_caches():
    """Drop cached snapshots and baked run surfaces (useful in tests/resets)."""
    _SNAP_CACHE.clear()
    _GLIMPSE_CACHE.clear()
    _STATIC_CACHE.clear()
    _RUN_CACHE.clear()


def _conv(surf, alpha=False):
    """Match display pixel format when a display exists for fastest SDL blits."""
    try:
        if pygame.display.get_surface() is not None:
            return surf.convert_alpha() if alpha else surf.convert()
    except Exception:
        pass
    return surf


# ── easing & utility math ──────────────────────────────────────────────────
def _clamp(v, lo=0.0, hi=1.0):
    return lo if v < lo else (hi if v > hi else v)


def _ease_out_cubic(x):
    x = _clamp(x)
    inv = 1.0 - x
    return 1.0 - inv * inv * inv


def _ease_out_back(x, s=1.35):
    x = _clamp(x)
    t = x - 1.0
    return 1.0 + t * t * ((s + 1.0) * t + s)


def _ease_in_cubic(x):
    x = _clamp(x)
    return x * x * x


def _ease_in_out(x):
    x = _clamp(x)
    return x * x * (3.0 - 2.0 * x)


def _mix_col(a, b, t):
    t = _clamp(t)
    return (
        int(a[0] + (b[0] - a[0]) * t),
        int(a[1] + (b[1] - a[1]) * t),
        int(a[2] + (b[2] - a[2]) * t),
    )


def _reduced_motion():
    try:
        if getattr(STATE, "reduced_motion", False):
            return True
        from core.user_settings import SETTINGS
        return bool(SETTINGS.reduced_motion)
    except Exception:
        return False


def _scanlines_small(w, h, alpha=36):
    key = ("scan_sm", w, h, alpha)
    surf = _STATIC_CACHE.get(key)
    if surf is None:
        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        for y in range(0, h, 3):
            surf.fill((0, 0, 0, alpha), (0, y, w, 1))
        surf = _conv(surf, alpha=True)
        _STATIC_CACHE[key] = surf
    return surf


def _combined_overlay():
    """One cached full-screen scanline + vignette surface (single blit/frame)."""
    key = ("overlay_full", WIDTH, HEIGHT)
    surf = _STATIC_CACHE.get(key)
    if surf is None:
        surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        for y in range(0, HEIGHT, 3):
            surf.fill((0, 0, 0, 20), (0, y, WIDTH, 1))
        steps = 14
        for i in range(steps):
            frac = 1.0 - i / float(steps)
            a = int(124 * (frac ** 2.1))
            pad_x = int(i * (WIDTH * 0.025))
            pad_y = int(i * (HEIGHT * 0.025))
            rect = pygame.Rect(pad_x, pad_y, WIDTH - pad_x * 2, HEIGHT - pad_y * 2)
            if rect.w > 2 and rect.h > 2:
                pygame.draw.rect(surf, (0, 0, 0, a), rect, max(6, int(WIDTH * 0.028)))
        surf = _conv(surf, alpha=True)
        _STATIC_CACHE[key] = surf
    return surf


def _static_bg(route):
    """Cached opaque gradient + tactical grid background (0.05 ms blit)."""
    key = ("bg", route)
    surf = _STATIC_CACHE.get(key)
    if surf is None:
        th = THEMES[route]
        surf = pygame.Surface((WIDTH, HEIGHT))
        top = th["bg"]
        bot = _mix_col(th["bg_hi"], th["bg"], 0.42)
        for y in range(0, HEIGHT, 4):
            surf.fill(_mix_col(top, bot, y / float(HEIGHT)), (0, y, WIDTH, 4))
        grid_col = _mix_col(th["bg"], th["accent_dim"], 0.24)
        for gx in range(50, WIDTH, 100):
            pygame.draw.line(surf, grid_col, (gx, 0), (gx, HEIGHT), 1)
        for gy in range(50, HEIGHT, 100):
            pygame.draw.line(surf, grid_col, (0, gy), (WIDTH, gy), 1)
        surf = _conv(surf, alpha=False)
        _STATIC_CACHE[key] = surf
    return surf


def _flash_veil():
    if not _FLASH_VEIL:
        _FLASH_VEIL.append(_conv(pygame.Surface((WIDTH, HEIGHT)), alpha=False))
    return _FLASH_VEIL[0]


def _draw_flash(surface, col, alpha):
    if alpha <= 2:
        return
    veil = _flash_veil()
    veil.fill(col)
    veil.set_alpha(min(255, int(alpha)))
    surface.blit(veil, (0, 0))


# ── player choice resolution ───────────────────────────────────────────────
def _read_choices():
    """Collect the player's choices from slot flags, session memory and live STATE."""
    data = {}
    try:
        data.update(_get_campaign_choices() or {})
    except Exception:
        pass
    m4_live = getattr(STATE, "m4_tone", None)
    if "m4_tone" not in data and m4_live:
        try:
            data["m4_tone"] = int(m4_live[0]) if isinstance(m4_live, (list, tuple)) else int(m4_live)
        except Exception:
            pass
    m3_live = getattr(STATE, "mission3_tone", None)
    if "m3_tone" not in data and m3_live:
        data["m3_tone"] = list(m3_live)
    m7_preps_live = getattr(STATE, "m7_preps", None)
    if m7_preps_live:
        data["m7_preps"] = list(m7_preps_live)
    if getattr(STATE, "m7_crate", False):
        data["m7_crate"] = True
    if "m7_pig_dead" not in data and getattr(STATE, "mission7_stage", ""):
        data["m7_pig_dead"] = bool(getattr(STATE, "m7_pig_dead", False))
    return data


def _format_preps(preps):
    names = {"tractor": "TRACTOR", "shed": "SHED", "loft": "LOFT"}
    clean = [names[p] for p in (preps or ()) if p in names]
    if not clean:
        return None
    return " + ".join(clean[:2])


def build_flashback_cards(route, choices=None):
    """Build the 7 ordered campaign flashback descriptors for ``route`` and ``choices``."""
    route = "duty" if route == "duty" else "revenge"
    ch = _read_choices() if choices is None else dict(choices)
    duty = route == "duty"

    walk_help = ch.get("walk_helped")
    m1_stealth = ch.get("m1_stealth")
    if walk_help == "kid":
        m1_stamp = "FED THE KID / KEPT PLATE"
        m1_pill = "M1: HELPED KID"
        m1_is_choice = True
    elif walk_help == "woman":
        m1_stamp = "HELPED ELDER / SAFE 742"
        m1_pill = "M1: SAFE 742"
        m1_is_choice = True
    elif m1_stealth is True:
        m1_stamp = "SILENT ENTRY / LOGBOOK"
        m1_pill = "M1: GHOST ENTRY"
        m1_is_choice = True
    elif m1_stealth is False:
        m1_stamp = "LOUD BREACH / LOGBOOK"
        m1_pill = "M1: LOUD BREACH"
        m1_is_choice = True
    else:
        m1_stamp = "LOGBOOK HANDED TO VASILE"
        m1_pill = "M1: NOTEBOOK"
        m1_is_choice = False
    m1_echo = (
        '"Good. I\'ve got it. Later. You need sleep."'
        if duty else
        '"Read it before you hand it over!"'
    )

    m2_stamp = "AUTH CHAIN: VASILE, C." if duty else "FOUR GRAVES ON ROUTE 12"
    m2_echo = (
        '"Route\'s clean. I checked it myself."'
        if duty else
        'Gabi. Seby. Darius. Burning steel on Route 12.'
    )

    m3_tone = ch.get("m3_tone")
    m3_first = m3_tone[0] if isinstance(m3_tone, (list, tuple)) and m3_tone else None
    if m3_first == 0:
        m3_stamp = "CHOICE: SPAT DEFIANCE"
        m3_is_choice = True
    elif m3_first == 1:
        m3_stamp = "CHOICE: PROBED FOR THE FILE"
        m3_is_choice = True
    elif m3_first == 2:
        m3_stamp = "CHOICE: HELD SILENCE"
        m3_is_choice = True
    else:
        m3_stamp = "VOSTRAL AIRED AT 22:00"
        m3_is_choice = False
    m3_echo = (
        'You tore Balaceanu\'s lie open on live television.'
        if duty else
        '"Your captain\'s code opened that relay on the first try."'
    )

    m4_tone = ch.get("m4_tone")
    if isinstance(m4_tone, (list, tuple)):
        m4_tone = m4_tone[0] if m4_tone else None
    if m4_tone == 0:
        m4_stamp = "CHOICE: FOR THE STATE"
        m4_pill = "M4: THE STATE"
        m4_is_choice = True
        m4_echo = (
            '"The state. It outlasts every man who wears it."'
            if duty else
            'You chose the state - then learned who signed the order.'
        )
    elif m4_tone == 1:
        m4_stamp = "CHOICE: FOR THE PEOPLE"
        m4_pill = "M4: THE PEOPLE"
        m4_is_choice = True
        m4_echo = (
            '"Tools get pointed at the people too - remember that."'
            if duty else
            '"The people. The state is just the tool we point."'
        )
    else:
        m4_stamp = "HELD THE RADIO TOWER"
        m4_pill = "M4: RADIO TOWER"
        m4_is_choice = False
        m4_echo = (
            '"You don\'t need to see him. Trust me."'
            if duty else
            '"Vasile\'s name was on the chain." - "There always is."'
        )

    m5_kills = ch.get("m5_guard_kills")
    m5_civ = ch.get("m5_civ_saved")
    if m5_kills is not None:
        m5_is_choice = True
        k_int = int(m5_kills)
        if k_int == 0 and m5_civ:
            m5_stamp = "NO BLOOD / SAVED CIVILIAN"
            m5_pill = "M5: MERCY + SAVED"
        elif k_int == 0:
            m5_stamp = "CHOICE: SPARED PATROLS"
            m5_pill = "M5: SPARED GUARD"
        elif m5_civ:
            m5_stamp = "SAVED CIVILIAN / FOUGHT OUT"
            m5_pill = "M5: SAVED CIV"
        elif k_int >= 4:
            m5_stamp = "NO MERCY / FACES TURNED"
            m5_pill = "M5: NO MERCY"
        else:
            m5_stamp = "BROKE THROUGH QUARTER"
            m5_pill = "M5: FOUGHT OUT"
    elif m5_civ:
        m5_is_choice = True
        m5_stamp = "CHOICE: SAVED DETAINED MAN"
        m5_pill = "M5: SAVED CIV"
    else:
        m5_is_choice = False
        m5_stamp = "MARU OUT / UCILEV SPARED YOU"
        m5_pill = "M5: MARU ESCAPED"
    m5_echo = (
        'Retardovici dissolved parliament and folded KRAP into the Guard.'
        if duty else
        '"Not tonight. They haven\'t told me to yet."'
    )

    m6_alarm = ch.get("m6_alarm")
    if m6_alarm is False:
        m6_stamp = "GHOSTED BORDER / DRY LEAF"
        m6_is_choice = True
    elif m6_alarm is True:
        m6_stamp = "TRIPPED FLOODS / VOLKOV LOST"
        m6_is_choice = True
    else:
        m6_stamp = "VOLKOV LOST / VASILE CONFESSED"
        m6_is_choice = False
    m6_echo = (
        '"I chose the many. Let me get you into the mansion."'
        if duty else
        '"Route 12. Movement order. Authorization - that\'s Vasile\'s code."'
    )

    prep_txt = _format_preps(ch.get("m7_preps"))
    pig_dead = ch.get("m7_pig_dead")
    if prep_txt:
        m7_stamp = "PREPS: " + prep_txt
        m7_pill = "M7: " + prep_txt
        m7_is_choice = True
    elif pig_dead is False:
        m7_stamp = "FARM RAID / PIG SURVIVED"
        m7_pill = "M7: PIG SAVED"
        m7_is_choice = True
    elif ch.get("m7_crate"):
        m7_stamp = "KRAP CRATE / FARM BURNED"
        m7_pill = "M7: BARN CRATE"
        m7_is_choice = True
    else:
        m7_stamp = "BODI'S FARM BURNED"
        m7_pill = "M7: FALLOW GROUND"
        m7_is_choice = False
    m7_echo = (
        'Bodi watched the barn collapse. "I\'m coming with you."'
        if duty else
        'Nothing left to burn. Bodi starts the truck.'
    )

    stamps = (
        (m1_stamp, m1_echo, m1_is_choice),
        (m2_stamp, m2_echo, False),
        (m3_stamp, m3_echo, m3_is_choice),
        (m4_stamp, m4_echo, m4_is_choice),
        (m5_stamp, m5_echo, m5_is_choice),
        (m6_stamp, m6_echo, m6_is_choice),
        (m7_stamp, m7_echo, m7_is_choice),
    )
    cards = []
    for idx, meta in enumerate(_CHAPTER_META):
        cid, day, mission, title, speaker = meta
        stamp, echo, is_choice = stamps[idx]
        cards.append({
            "idx": idx,
            "id": cid,
            "day": day,
            "mission": mission,
            "title": title,
            "speaker": speaker,
            "stamp": stamp,
            "echo": echo,
            "is_choice": is_choice,
        })
    record_pills = (m1_pill, m4_pill, m5_pill, m7_pill)
    return cards, record_pills


# ── snapshot capture + clean CRT fallback ──────────────────────────────────
def _scratch_surface():
    if not _SCRATCH:
        _SCRATCH.append(pygame.Surface((WIDTH, HEIGHT)))
    return _SCRATCH[0]


def _looks_blank(surf):
    w, h = surf.get_size()
    tot = 0
    for fx in (0.2, 0.35, 0.5, 0.65, 0.8):
        for fy in (0.25, 0.5, 0.75):
            r, g, b = surf.get_at((int(w * fx), int(h * fy)))[:3]
            tot += r + g + b
    return tot < 140


def _fallback_snapshot(route, idx):
    """Dark KR-7 dossier CRT fallback when ACARISTAN_CUTSCENE3D=0."""
    th = THEMES[route]
    cid, day, mission, title, who = _CHAPTER_META[idx]
    surf = pygame.Surface((SOLO_W, SOLO_H))
    surf.fill((10, 14, 16))
    for y in range(0, SOLO_H, 4):
        c = _mix_col(th["bg"], th["bg_hi"], y / float(SOLO_H))
        surf.fill(c, (0, y, SOLO_W, 4))
    for gx in range(32, SOLO_W, 64):
        pygame.draw.line(surf, th["accent_dim"], (gx, 0), (gx, SOLO_H), 1)
    for gy in range(32, SOLO_H, 64):
        pygame.draw.line(surf, th["accent_dim"], (0, gy), (SOLO_W, gy), 1)
    try:
        bust = _radio._portrait(who, 144, th["accent"])
        bx, by = 48, (SOLO_H - 144) // 2
        pygame.draw.rect(surf, (8, 10, 12), (bx - 6, by - 6, 156, 156))
        surf.blit(bust, (bx, by))
        pygame.draw.rect(surf, th["accent"], (bx - 6, by - 6, 156, 156), 2)
    except Exception:
        pass
    f5 = _pixfont.font("R5", 2)
    f7 = _pixfont.font("R7", 3)
    f5.draw(surf, "%s // %s" % (day, mission), (230, 112), th["secondary"])
    f7.draw(surf, title, (230, 146), th["ink"])
    f5.draw(surf, "SUBJECT: " + who, (230, 198), th["accent_bright"])
    return surf


def _capture_snapshot(route, idx):
    """Capture one real 3D cutscene frame into cached ``(solo, solo_pan, ghost)``."""
    key = (route, idx)
    hit = _SNAP_CACHE.get(key)
    if hit is not None:
        return hit

    solo = None
    if os.environ.get("ACARISTAN_CUTSCENE3D", "1").strip() != "0":
        scene_id, sample_t, preload_mod, direct = _CAPTURE_SPECS[route][idx]
        try:
            mod = importlib.import_module(preload_mod)
            scratch = _scratch_surface()
            scratch.fill((0, 0, 0))
            ok = True
            if direct is not None:
                fn_name, extra_arg = direct
                fn = getattr(mod, fn_name)
                if extra_arg is not None:
                    res = fn(extra_arg, scratch, sample_t)
                    ok = res is not False
                else:
                    fn(scratch, sample_t)
            else:
                fn = _scene_renderer(scene_id)
                if fn is not None:
                    fn(scratch, sample_t)
                else:
                    ok = False
            # Trim the top 24 px (source cutscene scene-label strip) and bottom 18 px
            # (M6/M7 bottom black lip) so no source text overlaps our card headers/pills.
            crop_top = SCENE_TOP + 24
            crop_h = max(120, (SCENE_BOT - SCENE_TOP) - 42)
            band = scratch.subsurface((0, crop_top, WIDTH, crop_h))
            if ok and not _looks_blank(band):
                solo = pygame.transform.smoothscale(band, (SOLO_W, SOLO_H))
        except Exception:
            solo = None

    if solo is None:
        solo = _fallback_snapshot(route, idx)

    solo_pan = pygame.transform.smoothscale(solo, (SOLO_PAN_W, SOLO_PAN_H))
    solo_pan.blit(_scanlines_small(SOLO_PAN_W, SOLO_PAN_H, 30), (0, 0))
    solo = _conv(solo, alpha=False)
    solo_pan = _conv(solo_pan, alpha=False)
    ghost = _conv(solo.copy(), alpha=False)

    triple = (solo, solo_pan, ghost)
    _SNAP_CACHE[key] = triple
    return triple


def _aspect_fill(src, dst_w, dst_h):
    sw, sh = src.get_size()
    if sw <= 0 or sh <= 0:
        return pygame.Surface((dst_w, dst_h))
    scale = max(dst_w / float(sw), dst_h / float(sh))
    nw = max(dst_w, int(round(sw * scale)))
    nh = max(dst_h, int(round(sh * scale)))
    scaled = pygame.transform.smoothscale(src, (nw, nh))
    out = pygame.Surface((dst_w, dst_h))
    out.blit(scaled, (0, 0), pygame.Rect((nw - dst_w) // 2, (nh - dst_h) // 2, dst_w, dst_h))
    return out


def _build_destination_pack(route):
    """Capture the real 3D M8 shot + pre-baked pan & darkened title backdrop."""
    hit = _GLIMPSE_CACHE.get(route)
    if hit is not None:
        return hit

    th = THEMES[route]
    captured = None
    if os.environ.get("ACARISTAN_CUTSCENE3D", "1").strip() != "0":
        mod_name, fn_name, sample_t, is_full = _DEST_SPECS[route]
        try:
            mod = importlib.import_module(mod_name)
            fn = getattr(mod, fn_name)
            scratch = _scratch_surface()
            scratch.fill((0, 0, 0))
            fn(scratch, sample_t)
            region = scratch if is_full else scratch.subsurface((0, SCENE_TOP, WIDTH, SCENE_BOT - SCENE_TOP))
            if not _looks_blank(region):
                captured = region.copy() if is_full else _aspect_fill(region, WIDTH, HEIGHT)
        except Exception:
            captured = None

    if captured is None:
        solo, _, _ = _capture_snapshot(route, 6)
        captured = _aspect_fill(solo, WIDTH, HEIGHT)

    # Bake subtle route tint directly into the destination vista (0 per-frame SRCALPHA!)
    tinted = captured.copy()
    veil = pygame.Surface((WIDTH, HEIGHT))
    veil.fill(th["accent_dim"])
    veil.set_alpha(40)
    tinted.blit(veil, (0, 0))
    dest_1000 = _conv(tinted, alpha=False)
    dest_pan = _conv(pygame.transform.smoothscale(tinted, (DEST_PAN_W, DEST_PAN_H)), alpha=False)

    # Pre-bake the Phase 5 darkened backdrop once (zero copy/alpha per frame!)
    reveal_bg = _static_bg(route).copy()
    ghost = dest_1000.copy()
    ghost.set_alpha(76)
    reveal_bg.blit(ghost, (0, 0))
    reveal_bg = _conv(reveal_bg, alpha=False)

    pack = (dest_1000, dest_pan, reveal_bg)
    _GLIMPSE_CACHE[route] = pack
    return pack


# ── pre-baked UI surfaces for zero-lag playback ────────────────────────────
def _draw_chamfer_frame(surface, rect, fill, border, thickness=2, corner=8):
    r = pygame.Rect(rect)
    if fill is not None:
        surface.fill(fill, r)
    pygame.draw.rect(surface, border, r, thickness)
    cl = min(corner, r.w // 4, r.h // 4)
    hi = _mix_col(border, (255, 255, 255), 0.35)
    for x, y, sx, sy in (
        (r.left, r.top, 1, 1),
        (r.right - 1, r.top, -1, 1),
        (r.left, r.bottom - 1, 1, -1),
        (r.right - 1, r.bottom - 1, -1, -1),
    ):
        pygame.draw.line(surface, hi, (x, y), (x + sx * cl, y), 2)
        pygame.draw.line(surface, hi, (x, y), (x, y + sy * cl), 2)


def _bake_stamp(text, col, bg_col, angle_deg, is_choice):
    f = _pixfont.font("R7", 2)
    tw, th = f.size(text)
    pad_x, pad_y = 14, 8
    bw, bh = tw + pad_x * 2, th + pad_y * 2
    tag = pygame.Surface((bw, bh), pygame.SRCALPHA)
    tag.fill((*bg_col, 236))
    pygame.draw.rect(tag, (*col, 248), (0, 0, bw, bh), 2)
    if is_choice:
        pygame.draw.rect(tag, (*_mix_col(col, (255, 255, 255), 0.45), 185), (4, 4, bw - 8, bh - 8), 1)
    f.draw(tag, text, (pad_x + 1, pad_y + 1), (0, 0, 0))
    f.draw(tag, text, (pad_x, pad_y), _mix_col(col, (255, 255, 255), 0.55) if is_choice else col)
    if abs(angle_deg) > 0.2:
        tag = pygame.transform.rotate(tag, angle_deg)
    return _conv(tag, alpha=True)


def _bake_collage_card(th, card, solo_surf, slot_rect):
    """Pre-render a collage tile into an opaque surface (0.04 ms blit per frame!)."""
    w, h = slot_rect.w, slot_rect.h
    surf = pygame.Surface((w, h))
    surf.fill((10, 12, 16))
    img_h = max(8, int(h * 0.74))
    img_w = max(8, w - 8)
    pic = pygame.transform.smoothscale(solo_surf, (img_w, img_h))
    surf.blit(pic, (4, 4))

    # Mission tag pill top-left
    f5 = _pixfont.font("R5", 2)
    m_lbl = "%s / %s" % (card["mission"].replace("MISSION ", "M"), card["day"].replace("DAY ", "D"))
    mw = f5.size(m_lbl)[0] + 10
    surf.fill((8, 10, 14), (6, 6, mw, 18))
    f5.draw(surf, m_lbl, (11, 10), th["accent_bright"])

    # Footer choice/memory strip
    foot_y = img_h + 6
    foot_h = h - foot_y - 4
    st_col = th["secondary"] if card["is_choice"] else th["ink"]
    txt = card["stamp"]
    while len(txt) > 8 and f5.size(txt)[0] > w - 16:
        txt = txt[:-2] + "."
    f5.draw(surf, txt, (8, foot_y + max(2, (foot_h - f5.cap * f5.scale) // 2)), st_col)
    pygame.draw.rect(surf, th["accent"], (0, 0, w, h), 1)

    # Also bake a bright highlighted copy for the sequential Phase 3B pulse!
    lit = surf.copy()
    hi_v = pygame.Surface((img_w, img_h))
    hi_v.fill(th["flash"])
    hi_v.set_alpha(46)
    lit.blit(hi_v, (4, 4))
    pygame.draw.rect(lit, th["accent_bright"], (0, 0, w, h), 2)

    return _conv(surf, alpha=False), _conv(lit, alpha=False)


def _bake_core_card(th):
    """Pre-bake the central Phase 3 hub body (only the charge bar animates)."""
    w, h = CORE_RECT.w, CORE_RECT.h
    surf = pygame.Surface((w, h))
    _draw_chamfer_frame(surf, (0, 0, w, h), (10, 14, 18), th["accent"], 2, 12)
    f5 = _pixfont.font("R5", 2)
    f7 = _pixfont.font("R7", 2)
    top_t = "CH %s - %s MHz" % (th["channel_num"], th["freq_str"])
    f5.draw(surf, top_t, (w // 2 - f5.size(top_t)[0] // 2, 12), th["secondary"])

    psz = 64
    py = 38
    p_left = pygame.Rect(w // 2 - psz - 14, py, psz, psz)
    p_right = pygame.Rect(w // 2 + 14, py, psz, psz)
    for pr, who in ((p_left, "BIRIBEL"), (p_right, th["partner"])):
        surf.fill((6, 8, 12), pr.inflate(4, 4))
        surf.blit(_radio._portrait(who, psz, th["accent"]), pr.topleft)
        pygame.draw.rect(surf, th["accent_bright"], pr.inflate(4, 4), 2)
    pygame.draw.line(surf, th["secondary"], (p_left.right + 4, py + psz // 2), (p_right.left - 4, py + psz // 2), 2)

    f7.draw(surf, th["op_title"], (w // 2 - f7.size(th["op_title"])[0] // 2, py + psz + 16), th["ink"])
    f5.draw(surf, th["core_tagline"], (w // 2 - f5.size(th["core_tagline"])[0] // 2, py + psz + 44), th["accent_bright"])
    return _conv(surf, alpha=False)


def _bake_lock_chassis(th):
    """Pre-bake the static KR-7 receiver faceplate for Phase 1."""
    card = pygame.Rect(110, 118, WIDTH - 220, 464)
    surf = _static_bg(th["route"]).copy()
    _draw_chamfer_frame(surf, card, _radio.CASE, th["accent"], thickness=2, corner=14)
    glass = pygame.Rect(card.x + 22, card.y + 22, card.w - 44, 156)
    _radio._bevel_box(surf, glass.inflate(4, 4), _radio.GLASS, _radio.CASE_LO, _radio.CASE_HI, 2)
    surf.fill(_radio.GLASS, glass)

    scr = pygame.Rect(card.x + 36, glass.bottom + 28, 168, 168)
    _radio._bevel_box(surf, scr.inflate(8, 8), (8, 10, 12), _radio.CASE_LO, _radio.CASE_HI, 2)
    surf.fill(_mix_col(th["accent"], (6, 8, 10), 0.86), scr)
    surf.blit(_radio._portrait(th["caller"], 168, th["accent"]), scr.topleft)
    surf.blit(_scanlines_small(scr.w, scr.h, 48), scr.topleft)

    ix = scr.right + 32
    iy = scr.y + 6
    f5 = _pixfont.font("R5", 2)
    f7_big = _pixfont.font("R7", 3)
    f7 = _pixfont.font("R7", 2)
    f5.draw(surf, "KR-7 FIELD RECEIVER // CARRIER LOCKED", (ix, iy), th["secondary"])
    f7_big.draw(surf, "CH %s - %s MHz" % (th["channel_num"], th["freq_str"]), (ix, iy + 28), th["accent_bright"])
    f7.draw(surf, th["channel_action"], (ix, iy + 78), th["ink"])
    pygame.draw.line(surf, th["accent_dim"], (ix, iy + 108), (card.right - 36, iy + 108), 2)
    return _conv(surf, alpha=False), card, glass, (ix, iy + 122)


def _render_fit_echo(text, color, max_w=SOLO_W - 12):
    """Render an echo caption guaranteed to stay strictly inside the card width."""
    for sz in (16, 15, 14, 13, 12):
        f = _kit.font(sz, "mono")
        if f.size(text)[0] <= max_w:
            return _conv(f.render(text, True, color), alpha=True)
    f = _kit.font(12, "mono")
    trimmed = text
    while len(trimmed) > 8 and f.size(trimmed + "...")[0] > max_w:
        trimmed = trimmed[:-1]
    return _conv(f.render(trimmed + "...", True, color), alpha=True)


def prepare(route=None):
    """Pre-capture all 3D frames & bake UI cards BEFORE the cutscene clock starts."""
    r = route or getattr(STATE, "m8_route", None) or "duty"
    r = "duty" if r == "duty" else "revenge"
    th = THEMES[r]
    cards, record_pills = build_flashback_cards(r)
    f_title = _kit.font(82, "display")

    tiles = []
    stamps_ang = []
    stamps_flat = []
    echo_surfs = []
    portraits = []
    for i, card in enumerate(cards):
        solo, _, _ = _capture_snapshot(r, i)
        slot_rect = COLLAGE_SLOTS[i][0]
        tiles.append(_bake_collage_card(th, card, solo, slot_rect))
        st_col = th["secondary"] if card["is_choice"] else th["accent_bright"]
        ang = -4.5 if i % 2 == 0 else 4.0
        stamps_ang.append(_bake_stamp(card["stamp"], st_col, th["stamp_bg"], ang, card["is_choice"]))
        stamps_flat.append(_bake_stamp(card["stamp"], st_col, th["stamp_bg"], 0.0, card["is_choice"]))
        echo_surfs.append(_render_fit_echo(card["echo"], th["ink"]))
        portraits.append(_conv(_radio._portrait(card["speaker"], 54, th["accent"]), alpha=False))

    _build_destination_pack(r)
    _combined_overlay()
    lock_pack = _bake_lock_chassis(th)
    core_card = _bake_core_card(th)
    title_fg = _conv(f_title.render(th["op_title"], True, th["ink"]), alpha=True)
    title_sh = _conv(f_title.render(th["op_title"], True, (0, 0, 0)), alpha=True)

    run = {
        "route": r,
        "cards": cards,
        "record_pills": record_pills,
        "tiles": tuple(tiles),
        "stamps_ang": tuple(stamps_ang),
        "stamps_flat": tuple(stamps_flat),
        "echo_surfs": tuple(echo_surfs),
        "portraits": tuple(portraits),
        "lock_pack": lock_pack,
        "core_card": core_card,
        "title_fg": title_fg,
        "title_sh": title_sh,
    }
    _RUN_CACHE[r] = run
    return run


def warm(route=None):
    """Alias for ``prepare(route)``."""
    return prepare(route)


def _get_run(route):
    hit = _RUN_CACHE.get(route)
    if hit is None:
        hit = prepare(route)
    return hit


# ── lightweight ambient motes ──────────────────────────────────────────────
def _draw_motes(surface, th, t_ms, count=24):
    w, h = WIDTH, HEIGHT
    duty = th["route"] == "duty"
    for i in range(count):
        h1 = ((i * 7919) % 1000) / 1000.0
        h2 = ((i * 5381 + 193) % 997) / 997.0
        age = ((t_ms * 0.00010 * (0.55 + h2)) + h1) % 1.0
        if duty:
            x = int((w * (0.04 + 0.92 * h1) + math.sin(t_ms * 0.0007 + i) * 16) % w)
            y = int(age * h)
            v = int(140 * math.sin(age * math.pi))
            col = (int(v * 0.65), int(v * 0.85), v)
        else:
            x = int(w * (0.05 + 0.90 * h1) + math.sin(t_ms * 0.0009 + i) * 14)
            y = int(h * (1.03 - age * 1.08))
            v = int(195 * (1.0 - age))
            col = (v, int(v * 0.52), int(v * 0.18))
        if 0 <= x < w - 2 and 0 <= y < h - 2 and v > 22:
            surface.fill(col, (x, y, 2, 2))


# ── Phase 1: KR-7 Carrier Lock-In (0 .. 2600 ms) ──────────────────────────
def _draw_phase_lock(surface, th, run, t_ms, red_motion):
    lock_bg, card, glass, recall_pos = run["lock_pack"]
    surface.blit(lock_bg, (0, 0))
    _draw_motes(surface, th, t_ms, 18)

    u = _clamp(t_ms / float(PHASE_LOCK_MS))
    lock_k = _ease_out_back(_clamp((t_ms - 220) / 720.0), s=1.3)
    if red_motion:
        lock_k = _ease_out_cubic(_clamp((t_ms - 220) / 720.0))

    # Oscilloscope carrier waveform inside glass
    surface.fill(_radio.GLASS, glass)
    mid_y = glass.centery - 6
    pts = []
    amp = (12.0 + 34.0 * _clamp(u * 1.35)) * (1.0 + 0.30 * max(0.0, (u - 0.78) / 0.22))
    if red_motion:
        amp = min(amp, 26.0)
    freq_mul = 0.042 if th["route"] == "duty" else 0.056
    for sx in range(glass.x + 8, glass.right - 8, 6):
        rel = (sx - glass.centerx) / float(glass.w * 0.5)
        env = max(0.12, 1.0 - rel * rel * 0.72)
        wave = (
            math.sin(sx * freq_mul + t_ms * 0.017) * 0.65
            + math.sin(sx * freq_mul * 2.3 - t_ms * 0.027) * 0.35
        )
        pts.append((sx, int(mid_y + wave * amp * env)))
    if len(pts) >= 2:
        pygame.draw.lines(surface, th["accent_dim"], False, [(x, y + 2) for x, y in pts], 3)
        pygame.draw.lines(surface, th["accent_bright"], False, pts, 2)

    # Frequency scale + snapping amber needle
    scale_y = glass.bottom - 26
    x0, x1 = glass.x + 36, glass.right - 36
    pygame.draw.line(surface, (70, 84, 78), (x0, scale_y), (x1, scale_y), 2)
    f5 = _pixfont.font("R5", 2)
    for step in range(11):
        fv = 141.0 + step * 0.1
        tx = int(x0 + (step / 10.0) * (x1 - x0))
        pygame.draw.line(surface, (112, 126, 118), (tx, scale_y - 6), (tx, scale_y + 4), 2)
        if step in (0, 2, 5, 8, 10):
            lbl = "%.1f" % fv
            f5.draw(surface, lbl, (tx - f5.size(lbl)[0] // 2, scale_y + 8), th["muted"])

    cur_f = 141.5 + (th["freq"] - 141.5) * lock_k
    nx = int(x0 + _clamp((cur_f - 141.0) / 1.0) * (x1 - x0))
    pygame.draw.line(surface, _radio.AMBER, (nx, glass.y + 8), (nx, scale_y + 2), 3)
    surface.fill(_radio.AMBER, (nx - 6, glass.y + 8, 12, 6))

    # Typing recall line (finishes cleanly at ~1450 ms, then holds!)
    f7 = _pixfont.font("R7", 2)
    recall = "RECALLING FIELD RECORD: DAY 00 -> DAY 11"
    shown = recall[:int(len(recall) * _clamp((t_ms - 320) / 1100.0))]
    f7.draw(surface, shown, recall_pos, th["muted"])

    # Signal lock progress bar
    bar = pygame.Rect(card.x + 36, card.bottom - 44, card.w - 72, 16)
    surface.fill((12, 16, 20), bar)
    fill_w = int(bar.w * _ease_in_out(_clamp((t_ms - 180) / 2050.0)))
    surface.fill(th["accent"], (bar.x, bar.y, fill_w, bar.h))
    pygame.draw.rect(surface, th["accent_bright"], bar, 1)

    if t_ms >= PHASE_LOCK_MS - 260:
        fk = _clamp((t_ms - (PHASE_LOCK_MS - 260)) / 260.0)
        _draw_flash(surface, th["flash"], int((115 if red_motion else 210) * (fk * fk)))


# ── Phase 2: Accelerating Flashback Cascade (2600 .. 19100 ms) ────────────
def _draw_progress_strip(surface, th, active_idx):
    y = 22
    f5 = _pixfont.font("R5", 2)
    total_w = 7 * 114
    x0 = (WIDTH - total_w) // 2
    for i in range(7):
        rx = x0 + i * 114
        rect = pygame.Rect(rx, y, 102, 22)
        if i < active_idx:
            bg, fg, bd = th["stamp_bg"], th["muted"], th["accent_dim"]
        elif i == active_idx:
            bg, fg, bd = th["accent"], (10, 12, 16), th["accent_bright"]
        else:
            bg, fg, bd = (14, 16, 20), (76, 84, 92), (34, 38, 46)
        surface.fill(bg, rect)
        pygame.draw.rect(surface, bd, rect, 1)
        lbl = "M%d / D%02d" % (i + 1, (0, 1, 4, 6, 8, 10, 11)[i])
        f5.draw(surface, lbl, (rect.centerx - f5.size(lbl)[0] // 2, rect.y + 6), fg)


def _draw_phase_cascade(surface, th, run, route, t_ms, red_motion):
    idx = 6
    local_t = 0
    dur = BEAT_DURS_MS[6]
    for i, (s_ms, e_ms) in enumerate(BEAT_WINDOWS):
        if t_ms < e_ms:
            idx = i
            local_t = t_ms - s_ms
            dur = e_ms - s_ms
            break
    u = _clamp(local_t / float(dur))
    surface.blit(_static_bg(route), (0, 0))
    _draw_motes(surface, th, t_ms, 20)

    # Previous flashback ghost receding behind (zero .copy() — pre-allocated ghost!)
    if idx > 0:
        _, _, prev_ghost = _capture_snapshot(route, idx - 1)
        ga = int(64 * (1.0 - _clamp(u * 1.45)))
        if ga > 4:
            prev_ghost.set_alpha(ga)
            gx = (WIDTH - SOLO_W) // 2 + (-54 if idx % 2 else 54)
            gy = 132 + int(22 * u)
            surface.blit(prev_ghost, (gx, gy))

    card = run["cards"][idx]
    _, solo_pan, _ = _capture_snapshot(route, idx)

    enter_k = _ease_out_cubic(_clamp(local_t / 300.0))
    dirs = ((-1, 0), (1, 0), (-0.7, -0.5), (0.7, -0.5), (-1, 0.25), (1, 0.25), (0, 0.9))
    dx_dir, dy_dir = dirs[idx % len(dirs)]
    off_x = 0 if red_motion else int(dx_dir * 220 * (1.0 - enter_k))
    off_y = 0 if red_motion else int(dy_dir * 130 * (1.0 - enter_k))

    # Micro recoil kick right when the choice stamp slams in
    shk_x, shk_y = 0, 0
    if not red_motion and STAMP_DELAY_MS <= local_t < STAMP_DELAY_MS + 150:
        mag = 6.0 * (1.0 - (local_t - STAMP_DELAY_MS) / 150.0)
        shk_x = int(math.sin(local_t * 0.18 + idx) * mag)
        shk_y = int(math.cos(local_t * 0.22 + idx) * mag)

    frame = pygame.Rect((WIDTH - (SOLO_W + 24)) // 2 + off_x + shk_x,
                        94 + off_y + shk_y, SOLO_W + 24, SOLO_H + 92)
    _draw_chamfer_frame(surface, frame, (10, 12, 16), th["accent"], thickness=2, corner=14)

    f5 = _pixfont.font("R5", 2)
    f7 = _pixfont.font("R7", 2)
    hdr = "%s // %s - %s" % (card["day"], card["mission"], card["title"])
    f7.draw(surface, hdr, (frame.x + 16, frame.y + 12), th["accent_bright"])
    rec_lbl = "MEMORY %d/7" % (idx + 1)
    f5.draw(surface, rec_lbl, (frame.right - 16 - f5.size(rec_lbl)[0], frame.y + 15), th["secondary"])

    # Zero-scale Ken Burns pan across the pre-scaled 1.075x solo_pan buffer!
    img_rect = pygame.Rect(frame.x + 12, frame.y + 42, SOLO_W, SOLO_H)
    pan_x = (SOLO_PAN_W - SOLO_W) // 2
    pan_y = (SOLO_PAN_H - SOLO_H) // 2
    if not red_motion:
        drift = (u - 0.5) * (1.0 if idx % 2 == 0 else -1.0)
        pan_x = int(_clamp(0.5 + drift * 0.9, 0.0, 1.0) * (SOLO_PAN_W - SOLO_W))
        pan_y = int(_clamp(0.5 - (u - 0.5) * 0.7, 0.0, 1.0) * (SOLO_PAN_H - SOLO_H))
    surface.blit(solo_pan, img_rect.topleft, pygame.Rect(pan_x, pan_y, SOLO_W, SOLO_H))
    pygame.draw.rect(surface, th["accent_dim"], img_rect, 1)

    # Cached caller portrait badge
    pbox = pygame.Rect(img_rect.x + 12, img_rect.y + 12, 54, 54)
    surface.fill((8, 10, 14), pbox.inflate(4, 4))
    surface.blit(run["portraits"][idx], pbox.topleft)
    pygame.draw.rect(surface, th["accent"], pbox.inflate(4, 4), 2)

    # Pre-baked choice stamp (dynamically clamped inside img_rect; 0 alloc after slam!)
    if local_t >= STAMP_DELAY_MS:
        stamp_surf = run["stamps_flat"][idx] if red_motion else run["stamps_ang"][idx]
        cx = img_rect.right - stamp_surf.get_width() // 2 - 14
        cy = img_rect.bottom - stamp_surf.get_height() // 2 - 12
        if not red_motion and local_t < STAMP_DELAY_MS + STAMP_SLAM_MS:
            sk = _clamp((local_t - STAMP_DELAY_MS) / float(STAMP_SLAM_MS))
            sc = 1.65 - 0.65 * _ease_out_back(sk, s=1.15)
            sw = max(8, int(stamp_surf.get_width() * sc))
            sh = max(6, int(stamp_surf.get_height() * sc))
            s_draw = pygame.transform.scale(stamp_surf, (sw, sh))
            surface.blit(s_draw, s_draw.get_rect(center=(cx, cy)).topleft)
        else:
            surface.blit(stamp_surf, stamp_surf.get_rect(center=(cx, cy)).topleft)

    # Pre-rendered echo line
    et = run["echo_surfs"][idx]
    surface.blit(et, (frame.centerx - et.get_width() // 2, img_rect.bottom + 13))

    _draw_progress_strip(surface, th, idx)
    bot_lbl = "CH %s - %s MHz  //  %s" % (th["channel_num"], th["freq_str"], th["op_title"])
    f5.draw(surface, bot_lbl, (WIDTH // 2 - f5.size(bot_lbl)[0] // 2, HEIGHT - 28), th["muted"])

    if local_t < 115:
        fk = 1.0 - local_t / 115.0
        _draw_flash(surface, th["flash"], int((75 if red_motion else 155) * (fk * fk)))


# ── Phase 3: "Flashbacks All Together" Convergence (19100 .. 24800 ms) ────
def _draw_core_hub(surface, th, run, energy, scale=1.0):
    cx, cy = CORE_RECT.centerx, CORE_RECT.centery
    core_s = run["core_card"]
    if abs(scale - 1.0) > 0.012:
        rw = max(48, int(CORE_RECT.w * scale))
        rh = max(32, int(CORE_RECT.h * scale))
        scaled = pygame.transform.scale(core_s, (rw, rh))
        rect = scaled.get_rect(center=(cx, cy))
        surface.blit(scaled, rect.topleft)
    else:
        rect = CORE_RECT
        surface.blit(core_s, rect.topleft)

    # Crisp double outline pulse (zero SRCALPHA allocation!)
    bd = _mix_col(th["accent"], (255, 255, 255), 0.45 * energy)
    pygame.draw.rect(surface, th["accent_dim"], rect.inflate(10, 10), 2)
    pygame.draw.rect(surface, bd, rect, 2)

    if rect.w >= 200:
        bar = pygame.Rect(rect.x + 22, rect.bottom - 22, rect.w - 44, 8)
        surface.fill((16, 20, 26), bar)
        surface.fill(bd, (bar.x, bar.y, int(bar.w * _clamp(energy)), bar.h))


def _draw_phase_collage(surface, th, run, route, t_ms, red_motion):
    rel = t_ms - CASCADE_END_MS
    in_assemble = t_ms < COLLAGE_PULSE_START_MS
    in_implode = t_ms >= COLLAGE_IMPLODE_START_MS

    pulse_u = 0.0
    implode_u = 0.0
    if in_implode:
        implode_u = _clamp((t_ms - COLLAGE_IMPLODE_START_MS) / float(COLLAGE_IMPLODE_MS))
        pulse_u = 1.0
    elif not in_assemble:
        pulse_u = _clamp((t_ms - COLLAGE_PULSE_START_MS) / float(COLLAGE_PULSE_MS))

    surface.blit(_static_bg(route), (0, 0))
    _draw_motes(surface, th, t_ms, 22)

    cx0, cy0 = WIDTH // 2, HEIGHT // 2
    cur_rects = []
    lit_flags = []
    for i in range(7):
        base_r, fdx, fdy = COLLAGE_SLOTS[i]
        if in_assemble:
            stagger = i * 180
            if rel < stagger:
                cur_rects.append(None)
                lit_flags.append(False)
                continue
            k = _ease_out_back(_clamp((rel - stagger) / 480.0), s=1.02) if not red_motion else _ease_out_cubic(_clamp((rel - stagger) / 480.0))
            rx = int(base_r.x + fdx * (1.0 - k))
            ry = int(base_r.y + fdy * (1.0 - k))
            cur_rects.append(pygame.Rect(rx, ry, base_r.w, base_r.h))
            lit_flags.append((rel - stagger) < 240)
        elif not in_implode:
            bob_y = 0 if red_motion else int(math.sin(t_ms * 0.0042 + i * 0.9) * 3.0)
            cur_rects.append(base_r.move(0, bob_y))
            wave_pos = pulse_u * 8.0
            lit_flags.append(abs(wave_pos - i) < 0.72 or pulse_u > 0.86)
        else:
            e = _ease_in_cubic(implode_u)
            vx, vy = base_r.centerx - cx0, base_r.centery - cy0
            ang = 0.0 if red_motion else (0.55 * e * (1 if th["route"] == "duty" else -1))
            ca, sa = math.cos(ang), math.sin(ang)
            rx_v = (vx * ca - vy * sa) * (1.0 - e)
            ry_v = (vx * sa + vy * ca) * (1.0 - e)
            sc = max(0.16, 1.0 - 0.80 * e)
            nw = max(20, int(base_r.w * sc))
            nh = max(14, int(base_r.h * sc))
            cur_rects.append(pygame.Rect(int(cx0 + rx_v - nw // 2), int(cy0 + ry_v - nh // 2), nw, nh))
            lit_flags.append(True)

    # Radial convergence speedlines during implosion
    if in_implode and not red_motion:
        c = _mix_col(th["accent_dim"], th["accent_bright"], implode_u)
        r_out = 540 - 160 * implode_u
        r_in = max(26, 330 * (1.0 - implode_u))
        for k_line in range(24):
            ang = k_line * (math.tau / 24.0) + implode_u * 0.45
            ca, sa = math.cos(ang), math.sin(ang)
            p0 = (int(cx0 + ca * r_out), int(cy0 + sa * r_out))
            p1 = (int(cx0 + ca * r_in), int(cy0 + sa * r_in))
            pygame.draw.line(surface, c, p0, p1, 2 if k_line % 3 == 0 else 1)

    # Connecting signal traces / crimson red-string between all 7 cards and Core
    if not in_assemble:
        thread_k = _ease_out_cubic(_clamp(pulse_u * 2.0))
        if thread_k > 0.02:
            for a_i, b_i in CHAIN_EDGES:
                ra, rb = cur_rects[a_i], cur_rects[b_i]
                if ra and rb:
                    ax, ay = ra.centerx, ra.centery
                    bx, by = rb.centerx, rb.centery
                    pygame.draw.line(surface, th["accent_dim"], (ax, ay),
                                     (int(ax + (bx - ax) * thread_k), int(ay + (by - ay) * thread_k)), 2)
            for i, rr in enumerate(cur_rects):
                if rr is None:
                    continue
                ax, ay = rr.centerx, rr.centery
                pygame.draw.line(surface, th["thread"], (ax, ay),
                                 (int(ax + (cx0 - ax) * thread_k), int(ay + (cy0 - ay) * thread_k)), 2)
                pkt_u = (t_ms * 0.0018 + i * 0.14) % 1.0
                px = int(ax + (cx0 - ax) * pkt_u)
                py = int(ay + (cy0 - ay) * pkt_u)
                pygame.draw.circle(surface, th["accent_bright"], (px, py), 4)

    # Blit all 7 pre-baked opaque flashback cards (0 alloc in 3A/3B; fast scale in 3C!)
    for i in range(7):
        rr = cur_rects[i]
        if rr is None:
            continue
        card_norm, card_lit = run["tiles"][i]
        src = card_lit if lit_flags[i] else card_norm
        if rr.size == src.get_size():
            surface.blit(src, rr.topleft)
        else:
            scaled = pygame.transform.scale(src, rr.size)
            surface.blit(scaled, rr.topleft)

    core_energy = _clamp(rel / 4400.0) if not in_implode else 1.0
    core_scale = 1.0
    if in_assemble:
        core_scale = 0.88 + 0.12 * _ease_out_cubic(_clamp(rel / 650.0))
    elif in_implode:
        core_scale = 1.0 + 0.10 * math.sin(implode_u * math.pi) - 0.34 * (implode_u ** 3)
    _draw_core_hub(surface, th, run, core_energy, scale=core_scale)

    if in_implode and implode_u > 0.70:
        fk = (implode_u - 0.70) / 0.30
        _draw_flash(surface, th["flash"], int((145 if red_motion else 245) * (fk * fk)))


# ── Phase 4: Real 3D M8 Destination Glimpse (24800 .. 26900 ms) ───────────
def _draw_phase_glimpse(surface, th, route, t_ms, red_motion):
    dest_1000, dest_pan, _ = _build_destination_pack(route)
    gu = _clamp((t_ms - COLLAGE_END_MS) / float(IMPACT_FLASH_MS + GLIMPSE_MS))
    if red_motion:
        surface.blit(dest_1000, (0, 0))
    else:
        # Smooth camera drift across pre-scaled 1.09x real 3D M8 frame (zero smoothscale lag!)
        e = _ease_out_cubic(gu)
        max_dx = DEST_PAN_W - WIDTH
        max_dy = DEST_PAN_H - HEIGHT
        cx = int(max_dx * (0.20 + 0.60 * e)) if route == "duty" else int(max_dx * (0.75 - 0.50 * e))
        cy = int(max_dy * (0.62 - 0.32 * e))
        surface.blit(dest_pan, (0, 0), pygame.Rect(cx, cy, WIDTH, HEIGHT))

    # Minimal crisp corner viewfinder brackets & target tag
    pad = 36
    cl = 28
    bc = th["accent_bright"]
    for x, y, sx, sy in (
        (pad, pad, 1, 1),
        (WIDTH - pad, pad, -1, 1),
        (pad, HEIGHT - pad, 1, -1),
        (WIDTH - pad, HEIGHT - pad, -1, -1),
    ):
        pygame.draw.line(surface, bc, (x, y), (x + sx * cl, y), 2)
        pygame.draw.line(surface, bc, (x, y), (x, y + sy * cl), 2)

    f5 = _pixfont.font("R5", 2)
    tag = "TARGET: PRESIDENTIAL ESTATE" if route == "duty" else "TARGET: ROUTE 12 CATWALK"
    tw = f5.size(tag)[0] + 18
    surface.fill((8, 10, 14), (pad + 10, pad + 8, tw, 24))
    pygame.draw.rect(surface, th["accent"], (pad + 10, pad + 8, tw, 24), 1)
    f5.draw(surface, tag, (pad + 19, pad + 14), th["accent_bright"])

    if t_ms < GLIMPSE_START_MS:
        fk = 1.0 - _clamp((t_ms - COLLAGE_END_MS) / float(IMPACT_FLASH_MS))
        _draw_flash(surface, th["flash"], int((145 if red_motion else 245) * fk))

    if t_ms > REVEAL_START_MS - 180:
        dk = _clamp((t_ms - (REVEAL_START_MS - 180)) / 180.0)
        _draw_flash(surface, (0, 0, 0), int(240 * dk))


# ── Phase 5: Final Route Lock-In Card (26900 .. 31800 ms) ─────────────────
def _draw_phase_reveal(surface, th, run, route, t_ms, red_motion):
    rel = t_ms - REVEAL_START_MS
    _, _, reveal_bg = _build_destination_pack(route)
    surface.blit(reveal_bg, (0, 0))
    _draw_motes(surface, th, t_ms, 26)

    f5 = _pixfont.font("R5", 2)
    f7 = _pixfont.font("R7", 2)
    meta_k = _ease_out_cubic(_clamp(rel / 520.0))
    hdr = "MISSION 8 // THE CALL  -  CH %s / %s MHz" % (th["channel_num"], th["freq_str"])
    hy = int(172 - 14 * (1.0 - meta_k))
    f5.draw(surface, hdr, (WIDTH // 2 - f5.size(hdr)[0] // 2, hy), th["secondary"])

    fg = run["title_fg"]
    sh = run["title_sh"]
    ty = 216
    if not red_motion and rel < 620:
        title_k = _ease_out_back(_clamp((rel - 90) / 530.0), s=1.08)
        sc = 0.88 + 0.12 * title_k
        tw, th_px = max(10, int(fg.get_width() * sc)), max(10, int(fg.get_height() * sc))
        sh_d = pygame.transform.scale(sh, (tw, th_px))
        fg_d = pygame.transform.scale(fg, (tw, th_px))
        tx = WIDTH // 2 - tw // 2
        surface.blit(sh_d, (tx + 4, ty + 5))
        surface.blit(fg_d, (tx, ty))
    else:
        tx = WIDTH // 2 - fg.get_width() // 2
        surface.blit(sh, (tx + 4, ty + 5))
        surface.blit(fg, (tx, ty))

    rule_w = int(620 * _ease_out_cubic(_clamp((rel - 260) / 620.0)))
    ry = 320
    if rule_w > 4:
        pygame.draw.rect(surface, th["accent"], (WIDTH // 2 - rule_w // 2, ry, rule_w, 3))
        pygame.draw.rect(surface, th["accent_bright"], (WIDTH // 2 - rule_w // 4, ry, rule_w // 2, 3))

    if rel >= 400:
        f7.draw(surface, th["route_label"], (WIDTH // 2 - f7.size(th["route_label"])[0] // 2, ry + 22), th["accent_bright"])
        f5.draw(surface, th["subline"], (WIDTH // 2 - f5.size(th["subline"])[0] // 2, ry + 54), th["muted"])

    if rel >= 720:
        pk = _ease_out_cubic(_clamp((rel - 720) / 560.0))
        py = int(462 + 16 * (1.0 - pk))
        path_hdr = "CONVERGED FROM YOUR RECORD"
        f5.draw(surface, path_hdr, (WIDTH // 2 - f5.size(path_hdr)[0] // 2, py - 26), th["secondary"])
        record_pills = run["record_pills"]
        gap = 14
        pill_w = 208
        total_pw = len(record_pills) * pill_w + (len(record_pills) - 1) * gap
        px0 = (WIDTH - total_pw) // 2
        for i, plbl in enumerate(record_pills):
            pr = pygame.Rect(px0 + i * (pill_w + gap), py, pill_w, 34)
            surface.fill(th["stamp_bg"], pr)
            pygame.draw.rect(surface, th["accent_dim"], pr, 1)
            pygame.draw.rect(surface, th["accent"], (pr.x, pr.y, 4, pr.h))
            txt = plbl
            while len(txt) > 8 and f5.size(txt)[0] > pill_w - 18:
                txt = txt[:-2] + "."
            f5.draw(surface, txt, (pr.x + 12, pr.centery - f5.cap * f5.scale // 2), th["ink"])

    base_y = HEIGHT - 54
    pts = []
    for sx in range(120, WIDTH - 120, 8):
        dx = (sx - WIDTH // 2) / 380.0
        env = max(0.05, 1.0 - dx * dx)
        wv = math.sin(sx * 0.045 + t_ms * 0.011) * 8.0 * env
        pts.append((sx, int(base_y + wv)))
    if len(pts) >= 2:
        pygame.draw.lines(surface, th["accent_dim"], False, pts, 2)

    rem = TOTAL_MS - t_ms
    if rem < FADE_OUT_MS:
        fk = 1.0 - _clamp(rem / float(FADE_OUT_MS))
        _draw_flash(surface, (0, 0, 0), int(255 * fk))


# ── public cutscene entry points ───────────────────────────────────────────
def draw_flashback(surface, t_ms, route=None):
    """Render the ending-choice flashback convergence film at timestamp ``t_ms``."""
    r = route or getattr(STATE, "m8_route", None) or "duty"
    r = "duty" if r == "duty" else "revenge"
    th = THEMES[r]
    t = max(0, int(t_ms))
    red_motion = _reduced_motion()
    run = _get_run(r)

    if t < CASCADE_START_MS:
        _draw_phase_lock(surface, th, run, t, red_motion)
    elif t < CASCADE_END_MS:
        _draw_phase_cascade(surface, th, run, r, t, red_motion)
    elif t < COLLAGE_END_MS:
        _draw_phase_collage(surface, th, run, r, t, red_motion)
    elif t < REVEAL_START_MS:
        _draw_phase_glimpse(surface, th, r, t, red_motion)
    else:
        _draw_phase_reveal(surface, th, run, r, t, red_motion)

    surface.blit(_combined_overlay(), (0, 0))


def draw_duty(surface, t_ms):
    """Registered cutscene renderer for Duty ('HEAD OF STATE') ending convergence."""
    return draw_flashback(surface, t_ms, route="duty")


def draw_revenge(surface, t_ms):
    """Registered cutscene renderer for Revenge ('OLD FRIENDS') ending convergence."""
    return draw_flashback(surface, t_ms, route="revenge")
