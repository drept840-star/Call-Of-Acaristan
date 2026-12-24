import pygame
from engine.assets import load_image as _load_image  # RPE6 D5: raw loads via engine.assets
from engine.assets import configure_loaders as _configure_asset_loaders
from engine.assets import sprites as _sprites_facade
import math
import sys
import random
from engine.core import LEGACY_RNG as _rng_legacy  # RPE6 R6: named 'legacy' rng stream
import os
import time
def resource_path(relative_path):
    try:
        base_path = sys._MEIPASS
    except AttributeError:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)
_configure_asset_loaders(resource_path)
_sprites_facade.configure(resource_path)
try:
    from mobile import apply_mobile_strings as _apply_mob_strings
    _apply_mob_strings()
except Exception:
    pass
pygame.init()
from audio.audio import AudioManager
audio = AudioManager()
WIDTH, HEIGHT = 1000, 700


def windowed_size():
    """Largest 10:7 window that fits 85% of the desktop, never below the canvas."""
    info = pygame.display.Info()
    dw, dh = info.current_w, info.current_h
    try:
        from mobile import is_mobile_preview as _is_mobile_preview
        from mobile import preview_window_size as _preview_window_size
        if _is_mobile_preview():
            return _preview_window_size(dw, dh)
    except Exception:
        pass
    if dw <= 0 or dh <= 0:
        return (WIDTH, HEIGHT)
    scale = max(1.0, min(dw * 0.85 / WIDTH, dh * 0.85 / HEIGHT))
    return (int(WIDTH * scale), int(HEIGHT * scale))


# --- Display setup ---
# The OS window opens at windowed_size() physical pixels (1000x700 on small
# desktops, larger on 2K/4K); the user can resize it or
# fullscreen it (F11) to anything. `screen` is the game's FIXED 1000x700
# offscreen canvas: every draw call is authored in these coordinates, and
# `present()` letterboxes the canvas onto the window with the aspect ratio
# (10:7) preserved. The earlier pygame.SCALED path rendered the same logical
# surface but STRETCHED it to the window's aspect ratio -- on a 16:9
# fullscreen every glyph came out ~25% too wide, and a resized window
# distorted sprites the same way.
#
# Manual software scaling was retired once before for lag, but that version
# allocated its scale target every frame; the cached-intermediate presenter
# below (letterbox_rect/present) is what the old comment asked for.
# letterbox_rect() is the single source of the mapping, shared by present()
# and get_scaled_mouse(), so the pointer and the picture can never disagree.
#
# The Display setting selects WINDOWED/FULLSCREEN; fullscreen is borderless
# at the desktop size and the presenter pillarboxes the canvas inside it.
# RPE6 ADAPTER A-001: the engine App owns pygame init + the display. The
# set_mode size/caption are as before; the flags drop SCALED by design, and
# the engine's screen service is re-pointed at the canvas (game code, engine
# included, draws on the canvas -- the display surface belongs to present()).
from engine.core import App as _EngineApp
_android_boot = False
try:
    from mobile import is_android as _is_android_boot
    _android_boot = _is_android_boot()
except Exception:
    pass
if _android_boot:
    try:
        from mobile import android_display_size as _android_display_size
        _info = pygame.display.Info()
        _android_size = _android_display_size(_info.current_w, _info.current_h)
    except Exception:
        _android_size = (1516, HEIGHT)
    try:
        _engine_app = _EngineApp().boot(
            display_size=_android_size,
            display_flags=pygame.FULLSCREEN | pygame.SCALED,
            force_mode=True,
        )
    except Exception:
        _engine_app = _EngineApp().boot(
            display_size=(0, 0),
            display_flags=pygame.FULLSCREEN,
            force_mode=True,
        )
else:
    _engine_app = _EngineApp().boot(display_size=windowed_size(),
                                    display_flags=pygame.RESIZABLE,
                                    force_mode=True)
    _icon_path = resource_path(os.path.join("assets", "logo.ico"))
    if os.path.isfile(_icon_path):
        try:
            pygame.display.set_icon(_load_image(_icon_path))
        except Exception:
            pass
# Same object identity forever: consumers that copied `screen` at import stay
# valid across every set_mode (display-mode switches no longer rebind it).
screen = pygame.Surface((WIDTH, HEIGHT)).convert()
_engine_app.set_screen(screen)   # RPE6 A-001: engine draws on the canvas
from engine.audio import AudioMixer as _AudioMixer, PygameBackend as _PygameAudioBackend
_engine_audio = _AudioMixer(_PygameAudioBackend(adopt_existing=True))
_engine_audio.boot()
_engine_app.services.register("audio", _engine_audio, replace=True)
clock = pygame.time.Clock()
LETTER_H = 80
SCENE_TOP = LETTER_H
SCENE_BOT = HEIGHT - LETTER_H
SCENE_H = SCENE_BOT - SCENE_TOP
# ── Colours ──
C_BLACK = (5, 5, 8)
C_WHITE = (240, 240, 240)
C_GREY = (150, 150, 150)
C_ORANGE = (255, 120, 0)
C_BG_GAME = (45, 42, 38)
C_WALL = (120, 100, 80)
C_WALL_TOP = (140, 120, 95)
C_PLAYER_UNIFORM = (60, 70, 50)
C_PLAYER_SKIN = (210, 180, 140)
C_ENEMY_UNIFORM = (80, 60, 50)
C_ENEMY_SKIN = (190, 160, 130)
C_BULLET = (255, 230, 150)
C_BLOOD = (130, 10, 10)
C_TERMINAL = (50, 255, 150)
C_KRAP_BLUE = (35, 65, 110)
C_RAIN = (120, 130, 150, 180)
C_NARRATOR = (220, 220, 220)
C_COMMAND = (255, 180, 50)
# Faction colours
C_IPA_UNIFORM = (80, 60, 50)
C_IPA_ARMBAND = (180, 40, 40)
C_MAG_UNIFORM = (50, 55, 45)
C_MAG_BANDANA = (30, 30, 30)
C_KRAP_UNIFORM = (55, 65, 80)
C_CIVILIAN = (120, 180, 120)
C_SIGHT_CONE = (255, 220, 100, 30)
C_SIGHT_CONE_OUTLINE = (255, 220, 100, 60)
C_ALERT_SIGHT_CONE = (255, 60, 60, 45)
C_ALERT_SIGHT_CONE_OUTLINE = (255, 60, 60, 90)
# Character dialogue colours
C_VASILE = (100, 160, 220)
C_BIRIBEL = (200, 200, 200)
C_VOLKOV = (255, 100, 60)
C_FISHERMAN = (140, 140, 120)
C_MARU = (110, 200, 140)          # liaison green (matches missions.m4/m5 meta)
C_BALACEANU = (220, 90, 70)       # the antagonist - regime red
# One speaker -> accent table for every dialogue surface (cutscene box,
# radio widget ui/radio.py). Missions may still tint their own text, but the
# speaker's identity colour comes from here so it reads the same everywhere.
SPEAKER_COLORS = {
    "NARRATOR": C_NARRATOR,
    "COMMAND": C_COMMAND,
    "VASILE": C_VASILE,
    "CAPTAIN VASILE": C_VASILE,
    "BIRIBEL": C_BIRIBEL,
    "VOLKOV": C_VOLKOV,
    "OLD FISHERMAN": C_FISHERMAN,
    "FISHERMAN": C_FISHERMAN,
    "COMMANDER": C_ORANGE,
    "OLD SQUADMATE": (110, 150, 210),   # KRAP blue: a friend, whatever he wears now
    "UCILEV": (110, 150, 210),   # the OTHER man from that same Y-3 / KRAP 4 intake
    #   (not the old squadmate: two different faces, one cohort - see
    #   docs/FIXES_STORIES.md item 8).  Shared colour = shared KRAP-blue accent.
    "RADIO VOICE": C_COMMAND,
    "RADIO": C_COMMAND,
    "MARU": C_MARU,
    "MARU (reply)": C_MARU,   # manifest label for the M4 choice follow-ups
    "BODI": (226, 170, 98),   # M7 farmer: warm amber
    "ALEX": (122, 198, 234),  # M7 runner: cool sky blue
    "BALACEANU": C_BALACEANU,
    "BALACEANU (PA)": C_BALACEANU,   # M3 PA broadcasts / kill-order radio
    "LOYALIST COMMS": (220, 90, 70),
    "PRESIDENT RETARDOVICI": (230, 200, 120),
    "RETARDOVICI": (230, 200, 120),
    "PRESIDENTIAL PA": (230, 200, 120),
    "PA": (230, 200, 120),
    "PA SYSTEM": (230, 70, 70),
    "IPA DISPATCH": (205, 75, 60),
    "IPA": (205, 75, 60),
    "INTERCEPT": (150, 170, 190),
    "SYSTEM": (150, 170, 190),
    "GABI": (230, 150, 170),
    "SEBY": (160, 205, 95),
    "DARIUS": (205, 170, 110),
    "OLD WOMAN": (165, 145, 125),
    "HUNGRY KID": (160, 150, 130),
    "ENEMY": (205, 75, 60),
    "CIOCAN": (205, 75, 60),  # placeholder, hostile red
}
# ── Tile / world ──
TILE_SIZE = 64
# ── Enemy AI tuning ──
ENEMY_DETECT_RANGE = 350
ENEMY_ATTACK_RANGE = 200
ENEMY_FIRE_COOLDOWN = 60
ENEMY_DAMAGE = 18
ENEMY_HEAR_RADIUS = 300
PATH_RECALC_INTERVAL = 6
PATH_WAYPOINT_REACH = 32
PATH_STUCK_TIMEOUT = 20
PROBE_LEN = 128
# ── Fonts ──
# Bundled OFL faces first (IBM Plex Mono + Oswald); SysFont only as a last
# resort. SysFont("Consolas"/"Impact") silently degrades to pygame's bitmap
# font on any machine lacking those families, which made installs and
# screenshots machine-dependent.
_FONT_DIR = os.path.join(resource_path("assets"), "fonts")
_MONO_R = os.path.join(_FONT_DIR, "IBMPlexMono-Regular.ttf")
_MONO_B = os.path.join(_FONT_DIR, "IBMPlexMono-Bold.ttf")
_MONO_SB = os.path.join(_FONT_DIR, "IBMPlexMono-SemiBold.ttf")
_DISP = os.path.join(_FONT_DIR, "Oswald.ttf")
_DISP_PIXEL = os.path.join(_FONT_DIR, "Jersey15-Regular.ttf")
_MONO_PIXEL = os.path.join(_FONT_DIR, "DepartureMono-Regular.otf")


class _CrispFont:
    """Force hard-edged (antialias=False) pixel rasterization for bundled fonts."""
    __slots__ = ("_f", "_seen")

    def __init__(self, f):
        self._f = f
        self._seen = {}

    def render(self, text, antialias, color, background=None):
        # The HUD asks for the same few strings every frame. Callers get a copy: some set_alpha() it.
        try:
            key = (text, tuple(color), background and tuple(background))
            hit = self._seen.get(key)
        except TypeError:
            return self._raster(text, color, background)
        if hit is None:
            hit = self._raster(text, color, background)
            if pygame.display.get_surface() is None:
                return hit
            if len(self._seen) >= 256:
                self._seen.clear()
            self._seen[key] = hit
        return hit.copy()

    def _raster(self, text, color, background):
        if background is None:
            image = self._f.render(text, False, color)
        else:
            image = self._f.render(text, False, color, background)
        # antialias=False yields an 8-bit surface; convert so callers that
        # still smoothscale or alpha-composite text keep working.
        try:
            return image.convert_alpha() if image.get_flags() & pygame.SRCALPHA else image.convert()
        except Exception:
            return image

    def __getattr__(self, name):
        return getattr(self._f, name)


def _pick_font(*candidates):
    for path in candidates:
        if os.path.isfile(path):
            return path
    return candidates[-1]


def _load_font(path, size, fallback_family, bold=False):
    # RPE6 Phase 4: the loader lives in engine.text (same pygame calls, same
    # file-exists check and SysFont fallback; one font path for the whole tree).
    from engine.text import load_face as _load_face
    return _CrispFont(_load_face(path, size, fallback_family, bold))


_DISP_FACE = _pick_font(_DISP_PIXEL, _DISP)
_MONO_FACE_R = _pick_font(_MONO_PIXEL, _MONO_R)
_MONO_FACE_B = _pick_font(_MONO_PIXEL, _MONO_B)
_MONO_FACE_SB = _pick_font(_MONO_PIXEL, _MONO_SB)

font_title = _load_font(_DISP_FACE, 88, "Impact")
font_btn = _load_font(_MONO_FACE_SB, 22, "Consolas", True)
font_terminal = _load_font(_MONO_FACE_B, 22, "Consolas", True)
font_terminal_small = _load_font(_MONO_FACE_R, 12, "Consolas")
font_dialogue = _load_font(_MONO_FACE_B, 22, "Consolas", True)
font_speaker = _load_font(_DISP_FACE, 30, "Impact", True)
font_prompt = _load_font(_MONO_FACE_B, 15, "Consolas", True)
font_location = _load_font(_DISP_FACE, 45, "Impact")
font_location_sub = _load_font(_MONO_FACE_R, 18, "Consolas")
# ── Background image ──
bg_image_path = resource_path(os.path.join("assets", "bg.jpg"))
if os.path.exists(bg_image_path):
    try:
        bg_image = _load_image(bg_image_path, convert="opaque")
        bg_image = pygame.transform.scale(bg_image, (WIDTH, HEIGHT))
    except Exception as e:
        print(f"Failed to load menu background '{bg_image_path}': {e}")
        bg_image = pygame.Surface((WIDTH, HEIGHT)).convert()
        bg_image.fill((12, 16, 24))
else:
    bg_image = pygame.Surface((WIDTH, HEIGHT)).convert()
    bg_image.fill((12, 16, 24))
# ── Grain ──
# RPE6 B-002: the grain textures draw from their own named stream ("grain",
# derived from the master seed) instead of pulling 19,800 values out of the
# simulation stream at import time, which shifted every later legacy roll.
def make_grain(w, h, rng=None):
    r = rng if rng is not None else _rng_legacy
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    for _ in range(800):
        a = r.randint(3, 10)
        s.set_at((r.randint(0, w - 1), r.randint(0, h - 1)), (0, 0, 0, a))
    for _ in range(300):
        a = r.randint(2, 7)
        s.set_at(
            (r.randint(0, w - 1), r.randint(0, h - 1)), (255, 255, 240, a)
        )
    try:
        return s.convert_alpha()
    except Exception:
        return s
_grain_rng = _engine_app.rng.stream("grain")
GRAIN_VARIANTS = [make_grain(WIDTH, HEIGHT, _grain_rng) for _ in range(6)]
grain_idx = 0
grain_frame = 0
# ── Drawing helpers ──
def draw_sky_gradient(
    surface, top_color, bot_color, y_start=SCENE_TOP, y_end=SCENE_BOT
):
    for i in range(y_end - y_start):
        t = i / (y_end - y_start)
        r = int(top_color[0] + (bot_color[0] - top_color[0]) * t)
        g = int(top_color[1] + (bot_color[1] - top_color[1]) * t)
        b = int(top_color[2] + (bot_color[2] - top_color[2]) * t)
        pygame.draw.line(surface, (r, g, b), (0, y_start + i), (WIDTH, y_start + i))
def draw_building(surface, x, ground_y, w, h, base_col, win_col, win_lit_col, seed=0):
    rng = random.Random(seed)
    shadow = pygame.Surface((w + 8, h + 8), pygame.SRCALPHA)
    shadow.fill((0, 0, 0, 60))
    surface.blit(shadow, (x + 4, ground_y - h + 4))
    pygame.draw.rect(surface, base_col, (x, ground_y - h, w, h))
    for row in range(0, h, 18):
        pygame.draw.line(
            surface,
            (
                max(0, base_col[0] - 10),
                max(0, base_col[1] - 10),
                max(0, base_col[2] - 10),
            ),
            (x, ground_y - h + row),
            (x + w, ground_y - h + row),
            1,
        )
    for wy in range(ground_y - h + 12, ground_y - 10, 22):
        for wx in range(x + 8, x + w - 8, 16):
            lit = rng.random() > 0.45
            col = win_lit_col if lit else win_col
            pygame.draw.rect(surface, col, (wx, wy, 8, 12))
            if lit:
                glow = pygame.Surface((12, 16), pygame.SRCALPHA)
                glow.fill((*win_lit_col, 30))
                surface.blit(glow, (wx - 2, wy - 2))
    pygame.draw.rect(
        surface,
        (max(0, base_col[0] + 15), max(0, base_col[1] + 15), max(0, base_col[2] + 15)),
        (x, ground_y - h, w, 6),
    )
def draw_cityscape(surface, ground_y, palette, time_ticks, parallax=0.0):
    buildings_far = [
        (0, 180, 60, (22, 26, 32), (18, 18, 22), (55, 50, 35), 1),
        (55, 200, 70, (20, 24, 30), (18, 18, 22), (55, 50, 35), 2),
        (120, 160, 55, (24, 28, 34), (18, 18, 22), (55, 50, 35), 3),
        (170, 220, 65, (20, 24, 30), (18, 18, 22), (55, 50, 35), 4),
        (230, 190, 80, (22, 26, 32), (18, 18, 22), (55, 50, 35), 5),
        (305, 170, 60, (24, 28, 34), (18, 18, 22), (55, 50, 35), 6),
        (360, 240, 70, (20, 24, 30), (18, 18, 22), (55, 50, 35), 7),
        (425, 200, 90, (22, 26, 32), (18, 18, 22), (55, 50, 35), 8),
        (510, 180, 65, (24, 28, 34), (18, 18, 22), (55, 50, 35), 9),
        (570, 220, 75, (20, 24, 30), (18, 18, 22), (55, 50, 35), 10),
        (640, 195, 60, (22, 26, 32), (18, 18, 22), (55, 50, 35), 11),
        (695, 210, 80, (24, 28, 34), (18, 18, 22), (55, 50, 35), 12),
        (770, 175, 70, (20, 24, 30), (18, 18, 22), (55, 50, 35), 13),
        (835, 230, 65, (22, 26, 32), (18, 18, 22), (55, 50, 35), 14),
        (895, 185, 75, (24, 28, 34), (18, 18, 22), (55, 50, 35), 15),
        (960, 205, 60, (20, 24, 30), (18, 18, 22), (55, 50, 35), 16),
    ]
    px_far = parallax * 0.3
    for bx, bh, bw, bc, wc, wlc, seed in buildings_far:
        draw_building(surface, int(bx - px_far), ground_y, bw, bh, bc, wc, wlc, seed)
    buildings_mid = [
        (0, 270, 90, palette[0], (15, 15, 20), (70, 60, 38), 20),
        (85, 310, 80, palette[1], (15, 15, 20), (70, 60, 38), 21),
        (160, 250, 100, palette[0], (15, 15, 20), (70, 60, 38), 22),
        (255, 330, 75, palette[1], (15, 15, 20), (70, 60, 38), 23),
        (325, 280, 85, palette[0], (15, 15, 20), (70, 60, 38), 24),
        (405, 350, 90, palette[1], (15, 15, 20), (70, 60, 38), 25),
        (490, 270, 80, palette[0], (15, 15, 20), (70, 60, 38), 26),
        (565, 300, 95, palette[1], (15, 15, 20), (70, 60, 38), 27),
        (655, 320, 85, palette[0], (15, 15, 20), (70, 60, 38), 28),
        (735, 260, 90, palette[1], (15, 15, 20), (70, 60, 38), 29),
        (820, 340, 80, palette[0], (15, 15, 20), (70, 60, 38), 30),
        (895, 290, 95, palette[1], (15, 15, 20), (70, 60, 38), 31),
    ]
    px_mid = parallax * 0.6
    for bx, bh, bw, bc, wc, wlc, seed in buildings_mid:
        draw_building(surface, int(bx - px_mid), ground_y, bw, bh, bc, wc, wlc, seed)
    lamp_positions = [80, 220, 400, 580, 760, 920]
    for lx in lamp_positions:
        lx_offset = int(lx - parallax * 0.9)
        pygame.draw.rect(surface, (30, 32, 38), (lx_offset - 2, ground_y - 120, 4, 120))
        pygame.draw.rect(surface, (30, 32, 38), (lx_offset - 12, ground_y - 122, 14, 4))
        surface.blit(_get_skyline_halo(), (lx_offset - 42, ground_y - 136))
        pygame.draw.circle(surface, (220, 200, 130), (lx_offset - 6, ground_y - 122), 4)
_SKYLINE_HALO = None


def _get_skyline_halo():
    global _SKYLINE_HALO
    if _SKYLINE_HALO is None:
        halo = pygame.Surface((60, 40), pygame.SRCALPHA)
        for r in range(20, 0, -1):
            alpha = int(6 * r)
            pygame.draw.circle(halo, (200, 180, 100, alpha), (30, 20), r)
        _SKYLINE_HALO = _opt_alpha(halo)
    return _SKYLINE_HALO


def draw_rain(surface, drops, speed_mul=1.0, rng=None):
    """``rng``: respawn stream (default the global legacy RNG); M1 passes its seeded one."""
    from core import artpack  # lazy: config is imported by artpack
    rng = rng or _rng_legacy
    fast = _FAST_2D or (os.environ.get("ACA_FAST_2D", "").strip() == "1")
    for i, (x, y, spd) in enumerate(drops):
        ex = x - int(spd * 0.4)
        ey = y + int(spd * speed_mul)
        if not (fast and (i & 1)):
            tier = 0 if spd < 13 else (1 if spd < 17 else 2)
            st = artpack.get("rain_%d" % (tier + (3 if i % 2 else 0)))
            if st is not None:
                surface.blit(st, (x - st.get_width() + 1, y))
            else:
                pygame.draw.line(surface, C_RAIN, (x, y), (ex, ey), 1)
        drops[i] = (x - 1, ey, spd)
        if ey > SCENE_BOT:
            drops[i] = (
                rng.randint(0, WIDTH),
                SCENE_TOP - rng.randint(0, 40),
                spd,
            )
def rain_drawables(drops, speed_mul=1.0):
    """RPE6 Phase 6 twin of ``draw_rain``: same drop step, same legacy-rng respawns, as drawables
    (screen space). Submit it at the same point of the frame the painter ran at (B-032)."""
    from core import artpack  # lazy: config is imported by artpack
    from engine.render2d import LineDraw as _LineDraw, SCREEN as _SCREEN, SurfaceDraw as _SurfaceDraw  # lazy
    fast = _FAST_2D or (os.environ.get("ACA_FAST_2D", "").strip() == "1")
    for i, (x, y, spd) in enumerate(drops):
        ex = x - int(spd * 0.4)
        ey = y + int(spd * speed_mul)
        if not (fast and (i & 1)):
            tier = 0 if spd < 13 else (1 if spd < 17 else 2)
            st = artpack.get("rain_%d" % (tier + (3 if i % 2 else 0)))
            if st is not None:
                yield _SurfaceDraw(st, (x - st.get_width() + 1, y), space=_SCREEN)
            else:
                yield _LineDraw([(x, y), (ex, ey)], C_RAIN, 1, space=_SCREEN)
        drops[i] = (x - 1, ey, spd)
        if ey > SCENE_BOT:
            drops[i] = (
                _rng_legacy.randint(0, WIDTH),
                SCENE_TOP - _rng_legacy.randint(0, 40),
                spd,
            )
def _make_vignette(strength=130):
    vig = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    cx, cy = WIDTH // 2, (SCENE_TOP + SCENE_BOT) // 2
    max_r = int(math.hypot(WIDTH // 2, SCENE_H // 2)) + 10
    step = 6
    for r in range(max_r, 0, -step):
        t = 1.0 - (r / max_r)
        alpha = int(strength * t * t)
        alpha = min(alpha, strength)
        rw = int(r * 2)
        rh = int(r * 1.15)
        rect = (cx - r, cy - rh // 2, rw, rh)
        pygame.draw.ellipse(vig, (0, 0, 0, alpha), rect)
    try:
        return vig.convert_alpha()
    except Exception:
        return vig
VIGNETTE = _make_vignette(130)
_FAST_2D = os.environ.get("ACA_FAST_2D", "").strip() == "1"
_VIG_STRIPS = None


def _vignette_strips():
    """Four edge-border strips sliced from VIGNETTE (skips empty center on mobile)."""
    global _VIG_STRIPS
    if _VIG_STRIPS is None:
        pad = 72
        rects = (
            pygame.Rect(0, 0, WIDTH, pad),
            pygame.Rect(0, HEIGHT - pad, WIDTH, pad),
            pygame.Rect(0, pad, pad, HEIGHT - pad * 2),
            pygame.Rect(WIDTH - pad, pad, pad, HEIGHT - pad * 2),
        )
        strips = []
        for r in rects:
            s = _opt_alpha(VIGNETTE.subsurface(r).copy())
            strips.append((s, r.topleft))
        _VIG_STRIPS = tuple(strips)
    return _VIG_STRIPS


def draw_vignette(surface, strength=130):
    if _FAST_2D:
        for s, pos in _vignette_strips():
            surface.blit(s, pos)
        return
    surface.blit(VIGNETTE, (0, 0))
def draw_letterbox(surface):
    pygame.draw.rect(surface, (0, 0, 0), (0, 0, WIDTH, LETTER_H))
    pygame.draw.rect(surface, (0, 0, 0), (0, HEIGHT - LETTER_H, WIDTH, LETTER_H))
    pygame.draw.line(surface, (40, 40, 40), (0, LETTER_H), (WIDTH, LETTER_H), 1)
    pygame.draw.line(
        surface, (40, 40, 40), (0, HEIGHT - LETTER_H), (WIDTH, HEIGHT - LETTER_H), 1
    )
def _make_scanlines():
    sl = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    for y in range(SCENE_TOP, SCENE_BOT, 4):
        pygame.draw.line(sl, (0, 0, 0, 18), (0, y), (WIDTH, y))
    try:
        return sl.convert_alpha()
    except Exception:
        return sl
SCANLINES = _make_scanlines()
def draw_scanlines(surface):
    # Honor the Graphics → Scanlines toggle. Settings are pushed into the
    # shared SETTINGS singleton by acaristan.py; this is the single render-side
    # gate that actually turns the CRT overlay off when the user disables it.
    # Late import to avoid a config ↔ user_settings cycle at module load time.
    try:
        from core.user_settings import SETTINGS
        if not SETTINGS.scanlines:
            return
    except Exception:
        pass
    surface.blit(SCANLINES, (0, 0))
def _opt_opaque(s):
    try:
        return s.convert()
    except Exception:
        return s


def _opt_alpha(s):
    try:
        return s.convert_alpha()
    except Exception:
        return s


def _make_floor_texture():
    rng = random.Random(42)
    ts = 128
    surf = pygame.Surface((ts, ts))
    surf.fill(C_BG_GAME)
    for _ in range(400):
        x, y = rng.randint(0, ts - 1), rng.randint(0, ts - 1)
        v = rng.randint(-10, 10)
        base = C_BG_GAME
        c = (
            max(0, min(255, base[0] + v)),
            max(0, min(255, base[1] + v)),
            max(0, min(255, base[2] + v)),
        )
        surf.set_at((x, y), c)
    seam_col = (
        max(0, C_BG_GAME[0] - 10),
        max(0, C_BG_GAME[1] - 10),
        max(0, C_BG_GAME[2] - 10),
    )
    pygame.draw.line(surf, seam_col, (0, 0), (ts - 1, 0), 1)
    pygame.draw.line(surf, seam_col, (0, 0), (0, ts - 1), 1)
    for _ in range(6):
        sx = rng.randint(10, ts - 10)
        sy = rng.randint(10, ts - 10)
        sr = rng.randint(5, 18)
        patch = pygame.Surface((sr * 2, sr * 2), pygame.SRCALPHA)
        pygame.draw.ellipse(
            patch, (0, 0, 0, rng.randint(8, 16)), (0, 0, sr * 2, sr * 2)
        )
        surf.blit(patch, (sx - sr, sy - sr))
    for _ in range(2):
        cx = rng.randint(10, ts - 10)
        cy = rng.randint(10, ts - 10)
        pts = [(cx, cy)]
        for _ in range(rng.randint(1, 3)):
            cx += rng.randint(-15, 15)
            cy += rng.randint(-10, 20)
            pts.append((cx, cy))
        crack_col = (
            max(0, C_BG_GAME[0] - 16),
            max(0, C_BG_GAME[1] - 16),
            max(0, C_BG_GAME[2] - 16),
        )
        for i in range(len(pts) - 1):
            pygame.draw.line(surf, crack_col, pts[i], pts[i + 1], 1)
    return _opt_opaque(surf)
FLOOR_TILE = _make_floor_texture()
FLOOR_TILE_SIZE = 128
def _make_slum_floor():
    rng = random.Random(99)
    ts = 128
    base = (32, 30, 28)
    surf = pygame.Surface((ts, ts))
    surf.fill(base)
    for _ in range(600):
        x, y = rng.randint(0, ts - 1), rng.randint(0, ts - 1)
        v = rng.randint(-8, 8)
        c = (
            max(0, min(255, base[0] + v)),
            max(0, min(255, base[1] + v)),
            max(0, min(255, base[2] + v)),
        )
        surf.set_at((x, y), c)
    for _ in range(8):
        px = rng.randint(5, ts - 5)
        py = rng.randint(5, ts - 5)
        pr = rng.randint(8, 20)
        puddle = pygame.Surface((pr * 2, pr), pygame.SRCALPHA)
        pygame.draw.ellipse(puddle, (25, 30, 40, 60), (0, 0, pr * 2, pr))
        surf.blit(puddle, (px - pr, py - pr // 2))
    for _ in range(4):
        sx = rng.randint(0, ts)
        sy = rng.randint(0, ts)
        ex = sx + rng.randint(-30, 30)
        ey = sy + rng.randint(-20, 20)
        pygame.draw.line(
            surf,
            (max(0, base[0] - 12), max(0, base[1] - 12), max(0, base[2] - 12)),
            (sx, sy),
            (ex, ey),
            1,
        )
    return _opt_opaque(surf)
SLUM_FLOOR = _make_slum_floor()
def _make_container_tile(r_or_color=65, g=55, b=50):
    if isinstance(r_or_color, tuple):
        r, g, b = r_or_color
    else:
        r = r_or_color
    t = pygame.Surface((TILE_SIZE, TILE_SIZE))
    t.fill((r, g, b))
    for row in range(0, TILE_SIZE, 8):
        shade = -5 if (row // 8) % 2 == 0 else 5
        c = (
            max(0, min(255, r + shade)),
            max(0, min(255, g + shade)),
            max(0, min(255, b + shade)),
        )
        pygame.draw.line(t, c, (0, row), (TILE_SIZE, row), 1)
    rng = random.Random(hash((r, g, b)))
    for _ in range(4):
        rx = rng.randint(5, TILE_SIZE - 15)
        ry = rng.randint(5, TILE_SIZE - 15)
        rw = rng.randint(6, 18)
        rh = rng.randint(4, 12)
        rust = pygame.Surface((rw, rh), pygame.SRCALPHA)
        rust.fill((90, 50, 30, 40))
        t.blit(rust, (rx, ry))
    for corner_x, corner_y in [
        (4, 4),
        (TILE_SIZE - 6, 4),
        (4, TILE_SIZE - 6),
        (TILE_SIZE - 6, TILE_SIZE - 6),
    ]:
        pygame.draw.circle(
            t,
            (min(255, r + 20), min(255, g + 20), min(255, b + 20)),
            (corner_x, corner_y),
            3,
        )
        pygame.draw.circle(
            t,
            (max(0, r - 10), max(0, g - 10), max(0, b - 10)),
            (corner_x + 1, corner_y + 1),
            2,
        )
    return _opt_opaque(t)
def _make_warehouse_wall():
    t = pygame.Surface((TILE_SIZE, TILE_SIZE))
    t.fill((50, 48, 45))
    rng = random.Random(42)
    for _ in range(200):
        x = rng.randint(0, TILE_SIZE - 1)
        y = rng.randint(0, TILE_SIZE - 1)
        v = rng.randint(-6, 6)
        c = (50 + v, 48 + v, 45 + v)
        t.set_at((x, y), c)
    for row in range(0, TILE_SIZE, 16):
        shade = -8 if (row // 16) % 2 == 0 else 8
        pygame.draw.line(
            t, (42 + shade, 40 + shade, 38 + shade), (0, row), (TILE_SIZE, row), 1
        )
    pygame.draw.line(
        t, (40, 38, 35), (0, TILE_SIZE - 1), (TILE_SIZE - 1, TILE_SIZE - 1), 1
    )
    for _ in range(5):
        dx = rng.randint(0, TILE_SIZE - 1)
        dy = rng.randint(0, TILE_SIZE - 1)
        pygame.draw.circle(t, (55, 52, 48), (dx, dy), 2)
    return _opt_opaque(t)
CONTAINER_TILE_RED = _make_container_tile(80, 45, 40)
CONTAINER_TILE_BLUE = _make_container_tile(40, 55, 75)
CONTAINER_TILE_RUST = _make_container_tile(70, 55, 40)
CONTAINER_TILE_GREY = _make_container_tile(55, 55, 58)
WAREHOUSE_WALL = _make_warehouse_wall()
def _make_muzzle_flash():
    size = 80
    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    cx, cy = size // 2, size // 2
    for r in range(36, 0, -2):
        a = int(180 * (1 - r / 36))
        ratio = r / 36
        cr = int(255 * (1 - ratio * 0.3))
        cg = int(240 * (1 - ratio * 0.5))
        cb = int(180 * (1 - ratio * 0.8))
        pygame.draw.circle(surf, (cr, cg, cb, a), (cx, cy), r)
    pygame.draw.circle(surf, (255, 255, 240, 200), (cx, cy), 6)
    return _opt_alpha(surf)
MUZZLE_FLASH = _make_muzzle_flash()
class Particle:
    def __init__(self, x, y, color):
        self.x, self.y = x, y
        angle = _rng_legacy.uniform(0, math.pi * 2)
        speed = _rng_legacy.uniform(1, 6)
        self.dx = math.cos(angle) * speed
        self.dy = math.sin(angle) * speed
        self.life = _rng_legacy.randint(15, 35)
        self.color = color
        self.size = _rng_legacy.randint(2, 4)
    def update(self):
        self.x += self.dx
        self.y += self.dy
        self.dx *= 0.9
        self.dy *= 0.9
        self.life -= 1
        self.size = max(1, int(self.life / 8))
    def draw(self, surface, offset_x, offset_y):
        if self.life > 0:
            pygame.draw.rect(
                surface,
                self.color,
                (self.x - offset_x, self.y - offset_y, self.size, self.size),
            )
class Casing:
    CASING_W, CASING_H = 8, 4
    LIFETIME = 180
    def __init__(self, x, y, eject_angle):
        self.x, self.y = x, y
        spread = _rng_legacy.uniform(-0.3, 0.3)
        speed = _rng_legacy.uniform(5, 9)
        self.dx = math.cos(eject_angle + spread) * speed
        self.dy = math.sin(eject_angle + spread) * speed
        self.rot = _rng_legacy.uniform(0, math.pi * 2)
        self.rot_speed = _rng_legacy.uniform(-0.4, 0.4)
        self.life = self.LIFETIME
        self.grounded = False
    def rect(self):
        return pygame.Rect(
            self.x - self.CASING_W // 2,
            self.y - self.CASING_H // 2,
            self.CASING_W,
            self.CASING_H,
        )
    def update(self, walls=()):
        if not self.grounded:
            self.rot += self.rot_speed
            new_x = self.x + self.dx
            new_rect = pygame.Rect(
                new_x - self.CASING_W // 2,
                self.y - self.CASING_H // 2,
                self.CASING_W,
                self.CASING_H,
            )
            idx = new_rect.collidelist(walls) if walls else -1
            if idx != -1:
                w = walls[idx]
                if self.dx > 0:
                    new_rect.right = w.left
                elif self.dx < 0:
                    new_rect.left = w.right
                self.x = new_rect.centerx
                self.dx *= -0.3
                self.rot_speed *= 0.5
            else:
                self.x = new_x
            new_y = self.y + self.dy
            new_rect = pygame.Rect(
                self.x - self.CASING_W // 2,
                new_y - self.CASING_H // 2,
                self.CASING_W,
                self.CASING_H,
            )
            idx = new_rect.collidelist(walls) if walls else -1
            if idx != -1:
                w = walls[idx]
                if self.dy > 0:
                    new_rect.bottom = w.top
                elif self.dy < 0:
                    new_rect.top = w.bottom
                self.y = new_rect.centery
                self.dy *= -0.3
                self.rot_speed *= 0.5
            else:
                self.y = new_y
            self.dx *= 0.85
            self.dy *= 0.85
            self.rot_speed *= 0.88
            if abs(self.dx) < 0.05 and abs(self.dy) < 0.05:
                self.dx = 0
                self.dy = 0
                self.grounded = True
        self.life -= 1
    def draw(self, surface, offset_x, offset_y):
        if self.life <= 0:
            return
        sx = self.x - offset_x
        sy = self.y - offset_y
        hw = self.CASING_W / 2
        hh = self.CASING_H / 2
        cos_a = math.cos(self.rot)
        sin_a = math.sin(self.rot)
        corners = []
        for lx, ly in ((-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)):
            rx = lx * cos_a - ly * sin_a
            ry = lx * sin_a + ly * cos_a
            corners.append((sx + rx, sy + ry))
        pygame.draw.polygon(surface, (190, 155, 70), corners)
        pygame.draw.polygon(surface, (140, 110, 40), corners, 1)
# ── Door constants ──
C_DOOR = (100, 75, 55)
C_DOOR_FRAME = (65, 48, 35)
C_DOOR_HANDLE = (200, 180, 100)
C_DOOR_BOLD = (112, 85, 62)
DOOR_OPEN_RANGE = 56   # must exceed the collision stand-off distance
# (48px) plus horizontal offset, else a player approaching a door with
# even 1px of sideways drift never triggers it (KO playability audit,
# 2026-09-19: hard soft-lock at any offset approach).
DOOR_CLOSE_DELAY = 30
DOOR_MANUAL_OVERRIDE = 90
DOOR_INTERACT_RANGE = 64
DOOR_TILE = pygame.Surface((TILE_SIZE, TILE_SIZE))
DOOR_TILE.fill(C_DOOR)
pygame.draw.rect(DOOR_TILE, C_DOOR_FRAME, (0, 0, TILE_SIZE, TILE_SIZE), 3)
for px in range(8, TILE_SIZE - 8, 14):
    pygame.draw.line(DOOR_TILE, (58, 62, 65), (px, 6), (px, TILE_SIZE - 6), 1)
    pygame.draw.line(DOOR_TILE, (38, 42, 45), (px + 1, 6), (px + 1, TILE_SIZE - 6), 1)
pygame.draw.line(
    DOOR_TILE, (58, 62, 65), (6, TILE_SIZE // 3), (TILE_SIZE - 6, TILE_SIZE // 3), 2
)
pygame.draw.line(
    DOOR_TILE, (58, 62, 65),
    (6, TILE_SIZE * 2 // 3), (TILE_SIZE - 6, TILE_SIZE * 2 // 3), 2,
)
for rx, ry in [
    (6, 6), (TILE_SIZE - 6, 6), (6, TILE_SIZE - 6), (TILE_SIZE - 6, TILE_SIZE - 6),
]:
    pygame.draw.circle(DOOR_TILE, (80, 82, 85), (rx, ry), 3)
    pygame.draw.circle(DOOR_TILE, (60, 62, 65), (rx + 1, ry + 1), 2)
cx_d, cy_d = TILE_SIZE // 2, TILE_SIZE // 2
pygame.draw.circle(DOOR_TILE, (65, 68, 70), (cx_d, cy_d), 12, 2)
pygame.draw.circle(DOOR_TILE, (75, 78, 80), (cx_d, cy_d), 8, 1)
for angle in (0, 45, 90, 135):
    rad = math.radians(angle)
    ex = cx_d + int(math.cos(rad) * 10)
    ey = cy_d + int(math.sin(rad) * 10)
    pygame.draw.line(DOOR_TILE, (75, 78, 80), (cx_d, cy_d), (ex, ey), 2)
pygame.draw.circle(DOOR_TILE, C_DOOR_HANDLE, (cx_d, cy_d), 4)
pygame.draw.circle(DOOR_TILE, (200, 180, 120), (cx_d - 1, cy_d - 1), 2)
DOOR_FRAME_TILE = pygame.Surface((TILE_SIZE, TILE_SIZE), pygame.SRCALPHA)
pygame.draw.line(
    DOOR_FRAME_TILE, (*C_DOOR_FRAME, 80),
    (0, TILE_SIZE - 2), (TILE_SIZE, TILE_SIZE - 2), 3,
)
pygame.draw.line(DOOR_FRAME_TILE, (*C_DOOR_FRAME, 60), (2, 0), (2, TILE_SIZE), 2)
pygame.draw.line(
    DOOR_FRAME_TILE, (*C_DOOR_FRAME, 60),
    (TILE_SIZE - 2, 0), (TILE_SIZE - 2, TILE_SIZE), 2,
)
# ── Bay Door tiles ──
BAY_DOOR_BASE = (55, 52, 48)
BAY_DOOR_ACCENT = (68, 64, 58)
BAY_DOOR_DARK = (40, 38, 35)
BAY_DOOR_FRAME_COL = (50, 48, 45)
BAY_DOOR_TILE = pygame.Surface((TILE_SIZE, TILE_SIZE))
BAY_DOOR_TILE.fill(BAY_DOOR_BASE)
for row in range(0, TILE_SIZE, 8):
    shade = -8 if (row // 8) % 2 == 0 else 6
    c = (
        max(0, BAY_DOOR_BASE[0] + shade),
        max(0, BAY_DOOR_BASE[1] + shade),
        max(0, BAY_DOOR_BASE[2] + shade),
    )
    pygame.draw.line(BAY_DOOR_TILE, c, (0, row), (TILE_SIZE - 1, row), 2)
for col in (0, TILE_SIZE - 3):
    pygame.draw.line(BAY_DOOR_TILE, BAY_DOOR_ACCENT, (col, 0), (col, TILE_SIZE - 1), 3)
for ry in (12, TILE_SIZE - 12):
    pygame.draw.line(BAY_DOOR_TILE, BAY_DOOR_DARK, (4, ry), (TILE_SIZE - 5, ry), 1)
handle_x, handle_y = TILE_SIZE - 16, TILE_SIZE // 2
pygame.draw.rect(
    BAY_DOOR_TILE, (80, 75, 68), (handle_x - 2, handle_y - 6, 8, 12), border_radius=2
)
pygame.draw.circle(BAY_DOOR_TILE, (100, 95, 88), (handle_x + 2, handle_y), 3)
BAY_DOOR_FRAME_TILE = pygame.Surface((TILE_SIZE, TILE_SIZE), pygame.SRCALPHA)
pygame.draw.line(
    BAY_DOOR_FRAME_TILE, (*BAY_DOOR_FRAME_COL, 80),
    (0, TILE_SIZE - 2), (TILE_SIZE, TILE_SIZE - 2), 3,
)
pygame.draw.line(
    BAY_DOOR_FRAME_TILE, (*BAY_DOOR_FRAME_COL, 80), (2, 0), (2, TILE_SIZE), 3
)
pygame.draw.line(
    BAY_DOOR_FRAME_TILE, (*BAY_DOOR_FRAME_COL, 80),
    (TILE_SIZE - 2, 0), (TILE_SIZE - 2, TILE_SIZE), 3,
)
for track_x in (6, TILE_SIZE - 8):
    pygame.draw.line(
        BAY_DOOR_FRAME_TILE, (*BAY_DOOR_ACCENT, 60),
        (track_x, 0), (track_x, TILE_SIZE), 4,
    )
for roller_y in range(4, TILE_SIZE, 16):
    pygame.draw.circle(BAY_DOOR_FRAME_TILE, (*BAY_DOOR_ACCENT, 70), (6, roller_y), 3)
    pygame.draw.circle(
        BAY_DOOR_FRAME_TILE, (*BAY_DOOR_ACCENT, 70), (TILE_SIZE - 8, roller_y), 3
    )
BAY_W3 = TILE_SIZE * 3
BAY_DOOR_TILE_3W = pygame.Surface((BAY_W3, TILE_SIZE))
for bx in range(0, BAY_W3, TILE_SIZE):
    BAY_DOOR_TILE_3W.blit(BAY_DOOR_TILE, (bx, 0))
for sx in (TILE_SIZE, TILE_SIZE * 2):
    pygame.draw.rect(BAY_DOOR_TILE_3W, BAY_DOOR_BASE, (sx, 0, 3, TILE_SIZE))
    pygame.draw.rect(BAY_DOOR_TILE_3W, BAY_DOOR_DARK, (sx, 0, 1, TILE_SIZE))
BAY_DOOR_FRAME_3W = pygame.Surface((BAY_W3, TILE_SIZE), pygame.SRCALPHA)
pygame.draw.line(
    BAY_DOOR_FRAME_3W, (*BAY_DOOR_FRAME_COL, 80),
    (0, TILE_SIZE - 2), (BAY_W3, TILE_SIZE - 2), 3,
)
pygame.draw.line(
    BAY_DOOR_FRAME_3W, (*BAY_DOOR_FRAME_COL, 80), (2, 0), (2, TILE_SIZE), 3
)
pygame.draw.line(
    BAY_DOOR_FRAME_3W, (*BAY_DOOR_FRAME_COL, 80),
    (BAY_W3 - 2, 0), (BAY_W3 - 2, TILE_SIZE), 3,
)
for track_x in (6, BAY_W3 - 8):
    pygame.draw.line(
        BAY_DOOR_FRAME_3W, (*BAY_DOOR_ACCENT, 60),
        (track_x, 0), (track_x, TILE_SIZE), 4,
    )
for roller_y in range(4, TILE_SIZE, 16):
    pygame.draw.circle(BAY_DOOR_FRAME_3W, (*BAY_DOOR_ACCENT, 70), (6, roller_y), 3)
    pygame.draw.circle(
        BAY_DOOR_FRAME_3W, (*BAY_DOOR_ACCENT, 70), (BAY_W3 - 8, roller_y), 3
    )
# ── Shared rendering surfaces (used by walking_sim & mission) ──
wall_shadow = pygame.Surface((TILE_SIZE + 8, TILE_SIZE + 8), pygame.SRCALPHA)
pygame.draw.rect(wall_shadow, (0, 0, 0, 80), (4, 4, TILE_SIZE, TILE_SIZE), border_radius=4)
bullet_glow = pygame.Surface((16, 16), pygame.SRCALPHA)
pygame.draw.circle(bullet_glow, (255, 220, 100, 180), (8, 8), 6)
pygame.draw.circle(bullet_glow, (255, 255, 200, 100), (8, 8), 3)
bay_door_shadow = pygame.Surface((TILE_SIZE * 3 + 8, TILE_SIZE + 8), pygame.SRCALPHA)
pygame.draw.rect(bay_door_shadow, (0, 0, 0, 80), (4, 4, TILE_SIZE * 3, TILE_SIZE), border_radius=4)
player_shadow = pygame.Surface((36, 18), pygame.SRCALPHA)
pygame.draw.ellipse(player_shadow, (0, 0, 0, 100), (0, 0, 36, 18))
DOOR_TILE = _opt_opaque(DOOR_TILE)
DOOR_FRAME_TILE = _opt_alpha(DOOR_FRAME_TILE)
BAY_DOOR_TILE = _opt_opaque(BAY_DOOR_TILE)
BAY_DOOR_FRAME_TILE = _opt_alpha(BAY_DOOR_FRAME_TILE)
BAY_DOOR_TILE_3W = _opt_opaque(BAY_DOOR_TILE_3W)
BAY_DOOR_FRAME_3W = _opt_alpha(BAY_DOOR_FRAME_3W)
wall_shadow = _opt_alpha(wall_shadow)
bullet_glow = _opt_alpha(bullet_glow)
bay_door_shadow = _opt_alpha(bay_door_shadow)
player_shadow = _opt_alpha(player_shadow)

# Per-frame cache for get_scaled_mouse(): the pointer is reported in window
# pixels, the game draws in 1000x700 canvas pixels, and the mapping between
# them (letterbox_rect) is inverted here. Cached per (pos, window size) for
# the hover-check hot path.
_scaled_mouse_cache = None
_scaled_mouse_raw = None

_MOB_MOD = None
_MOB_TRIED = False


def _mobile_api():
    """Cached access to ``mobile`` helpers (zero per-frame import overhead)."""
    global _MOB_MOD, _MOB_TRIED
    if not _MOB_TRIED:
        _MOB_TRIED = True
        try:
            import mobile as _m
            _MOB_MOD = _m
        except Exception:
            _MOB_MOD = None
    return _MOB_MOD


def _mobile_fill_mode():
    """0=WIDE (up to 16:9), 1=FULL (edge-to-edge), 2=FIT (exact 10:7)."""
    try:
        from core.user_settings import SETTINGS as _s
        return int(getattr(_s, "mobile_fill_mode", 0))
    except Exception:
        return 0


def letterbox_rect(window_w, window_h):
    """Where the 1000x700 canvas lands in a window of this size: (x, y, w, h).

    On desktop PC this always preserves the exact 10:7 aspect ratio with
    black bars on the overflow axis. On Mobile / Android Preview it honours
    ``SETTINGS.mobile_fill_mode`` (0=WIDE up to 16:9, 1=FULL edge-to-edge,
    2=FIT exact 10:7) so wide phone screens avoid excessive empty bars.
    present() blits here and window_to_canvas()/get_scaled_mouse() invert
    this exact mapping so pointer and picture always agree.
    """
    if not WIDTH or not HEIGHT or window_w <= 0 or window_h <= 0:
        return (0, 0, max(1, int(window_w)), max(1, int(window_h)))
    mob = _mobile_api()
    if mob is not None and mob.is_mobile():
        mode = _mobile_fill_mode()
        if mode == 1:
            return (0, 0, int(window_w), int(window_h))
        if mode == 0 and (window_w / float(window_h)) > (WIDTH / float(HEIGHT)):
            # WIDE: full display height, relaxed horizontal aspect up to 16:9
            # (fills 100% of 16:9 screens and ~80-88% of 19.5:9/20:9 phones).
            sh = int(window_h)
            base_w = int(round(sh * WIDTH / float(HEIGHT)))
            wide_w = int(round(sh * (16.0 / 9.0)))
            sw = max(base_w, min(int(window_w), wide_w))
            return ((int(window_w) - sw) // 2, 0, sw, sh)
    scale = min(window_w / WIDTH, window_h / HEIGHT)
    sw = max(1, int(WIDTH * scale))
    sh = max(1, int(HEIGHT * scale))
    return ((window_w - sw) // 2, (window_h - sh) // 2, sw, sh)


# Letterbox presentation state. present() runs once per frame: the scaled
# intermediate is cached per window size (a per-frame allocation here was a
# measured hitch source), and the bars are repainted only when the window
# changes size (or narrow cached side rails on mobile).
_PRESENT_CACHE = {
    "target": None,
    "rect": None,
    "scaled": None,
    "rail_l": None,
    "rail_r": None,
    "rail_key": None,
}


def reset_present_cache():
    """Drop cached presentation state (after any set_mode/display/fill change)."""
    _PRESENT_CACHE["target"] = None
    _PRESENT_CACHE["rect"] = None
    _PRESENT_CACHE["scaled"] = None
    _PRESENT_CACHE["rail_l"] = None
    _PRESENT_CACHE["rail_r"] = None
    _PRESENT_CACHE["rail_key"] = None


def _ensure_mobile_rails(dw, dh, ox, sw):
    """Build cached ZARYA-86 dark gunmetal side rails once per layout."""
    rw = max(0, dw - (ox + sw))
    key = (ox, rw, dh)
    if _PRESENT_CACHE["rail_key"] == key:
        return _PRESENT_CACHE["rail_l"], _PRESENT_CACHE["rail_r"]
    _PRESENT_CACHE["rail_key"] = key

    def _make_rail(w, is_left):
        if w <= 0 or dh <= 0:
            return None
        s = pygame.Surface((w, dh))
        s.fill((11, 14, 13))
        # Subtle tactical vertical seam + amber accent tick near playfield edge
        edge_x = w - 1 if is_left else 0
        inner_x = max(0, w - 2) if is_left else min(w - 1, 1)
        pygame.draw.line(s, (34, 38, 34), (inner_x, 0), (inner_x, dh), 1)
        pygame.draw.line(s, (78, 66, 44), (edge_x, 0), (edge_x, dh), 1)
        tick_h = max(24, dh // 12)
        pygame.draw.line(s, (186, 134, 54), (edge_x, dh // 2 - tick_h // 2),
                         (edge_x, dh // 2 + tick_h // 2), 1)
        try:
            return s.convert()
        except Exception:
            return s

    _PRESENT_CACHE["rail_l"] = _make_rail(ox, True)
    _PRESENT_CACHE["rail_r"] = _make_rail(rw, False)
    return _PRESENT_CACHE["rail_l"], _PRESENT_CACHE["rail_r"]


def present(source=None):
    """Blit the 1000x700 game canvas onto the OS window, aspect locked (or
    mobile fill mode), and draw the touch overlay on top when on mobile.
    """
    display_surf = pygame.display.get_surface()
    if display_surf is None:
        return
    source = screen if source is None else source
    dw, dh = display_surf.get_size()
    mob = _mobile_api()
    _mob = bool(mob is not None and mob.is_mobile())

    if (dw, dh) == (WIDTH, HEIGHT):
        display_surf.blit(source, (0, 0))
        if _mob:
            mob.overlay().draw(display_surf)
        return

    ox, oy, sw, sh = letterbox_rect(dw, dh)
    rect_key = (dw, dh, ox, oy, sw, sh)
    if _mob:
        ov = mob.overlay()
        layout_changed = _PRESENT_CACHE["rect"] != rect_key
        # Never clear the center canvas area (about to be overwritten).
        # Paint full rails on layout change; afterwards repaint only dirty
        # overlay rects so idle rails cost ~0 ms while controls never smear.
        if ox > 0 or (ox + sw) < dw:
            rl, rr = _ensure_mobile_rails(dw, dh, ox, sw)
            rx0 = ox + sw
            rw = max(0, dw - rx0)
            if layout_changed:
                if rl is not None:
                    display_surf.blit(rl, (0, 0))
                if rr is not None:
                    display_surf.blit(rr, (rx0, 0))
            else:
                l_rect = pygame.Rect(0, 0, ox, dh) if rl is not None else None
                r_rect = pygame.Rect(rx0, 0, rw, dh) if rr is not None else None
                for dr in ov.dirty_rects():
                    if l_rect is not None:
                        cl = dr.clip(l_rect)
                        if cl.w > 0 and cl.h > 0:
                            display_surf.blit(rl, cl.topleft, cl)
                    if r_rect is not None:
                        cr = dr.clip(r_rect)
                        if cr.w > 0 and cr.h > 0:
                            display_surf.blit(rr, cr.topleft, (cr.x - rx0, cr.y, cr.w, cr.h))
        if oy > 0:
            bot_y = oy + sh
            if layout_changed:
                display_surf.fill((11, 14, 13), (0, 0, dw, oy))
                if bot_y < dh:
                    display_surf.fill((11, 14, 13), (0, bot_y, dw, dh - bot_y))
            else:
                t_rect = pygame.Rect(0, 0, dw, oy)
                b_rect = pygame.Rect(0, bot_y, dw, max(0, dh - bot_y))
                for dr in ov.dirty_rects():
                    ct = dr.clip(t_rect)
                    if ct.w > 0 and ct.h > 0:
                        display_surf.fill((11, 14, 13), ct)
                    if b_rect.h > 0:
                        cb = dr.clip(b_rect)
                        if cb.w > 0 and cb.h > 0:
                            display_surf.fill((11, 14, 13), cb)
        _PRESENT_CACHE["target"] = (dw, dh)
        _PRESENT_CACHE["rect"] = rect_key
    elif _PRESENT_CACHE["rect"] != rect_key:
        display_surf.fill((0, 0, 0))
        _PRESENT_CACHE["target"] = (dw, dh)
        _PRESENT_CACHE["rect"] = rect_key

    if (sw, sh) == (WIDTH, HEIGHT):
        # 1:1 blit (zero CPU scaling!).
        display_surf.blit(source, (ox, oy))
    else:
        _direct_ok = False
        if (
            ox >= 0 and oy >= 0 and (ox + sw) <= dw and (oy + sh) <= dh
            and source.get_bitsize() == display_surf.get_bitsize()
            and source.get_masks() == display_surf.get_masks()
        ):
            try:
                dest = (
                    display_surf
                    if (ox == 0 and oy == 0 and sw == dw and sh == dh)
                    else display_surf.subsurface((ox, oy, sw, sh))
                )
                pygame.transform.scale(source, (sw, sh), dest)
                _direct_ok = True
            except Exception:
                _direct_ok = False
        if not _direct_ok:
            scaled = _PRESENT_CACHE["scaled"]
            if scaled is None or scaled.get_size() != (sw, sh):
                scaled = _PRESENT_CACHE["scaled"] = pygame.Surface((sw, sh)).convert()
            pygame.transform.scale(source, (sw, sh), scaled)
            display_surf.blit(scaled, (ox, oy))

    if _mob:
        mob.overlay().draw(display_surf)


def window_to_canvas(wx, wy, display_size=None):
    """Map display-surface pixel coordinates ``(wx, wy)`` to 1000x700 canvas."""
    if display_size is None:
        display = pygame.display.get_surface()
        display_size = display.get_size() if display is not None else (WIDTH, HEIGHT)
    if display_size == (WIDTH, HEIGHT):
        return (
            max(0, min(WIDTH, int(wx))),
            max(0, min(HEIGHT, int(wy))),
        )
    ox, oy, sw, sh = letterbox_rect(*display_size)
    lx = int((wx - ox) * WIDTH / float(sw)) if sw > 0 else int(wx)
    ly = int((wy - oy) * HEIGHT / float(sh)) if sh > 0 else int(wy)
    return (
        max(0, min(WIDTH, lx)),
        max(0, min(HEIGHT, ly)),
    )


def get_mouse_pressed():
    """Mouse button state ``(left, mid, right)``, merged with held mobile touch buttons."""
    raw = pygame.mouse.get_pressed()
    mob = _mobile_api()
    if mob is not None and mob.is_mobile():
        t0, t1, t2 = mob.overlay().held_mouse_buttons()
        if t0 or t1 or t2:
            return (bool(raw[0] or t0), bool(raw[1] or t1), bool(raw[2] or t2))
    return raw


def get_scaled_mouse():
    """Return the mouse/touch position in the 1000x700 canvas space the game draws in."""
    global _scaled_mouse_cache, _scaled_mouse_raw
    mob = _mobile_api()
    if mob is not None and mob.is_mobile():
        ov = mob.overlay()
        pt = ov.pointer_canvas()
        if pt is not None:
            return pt
    raw_pos = pygame.mouse.get_pos()
    display = pygame.display.get_surface()
    display_size = display.get_size() if display is not None else (WIDTH, HEIGHT)
    fill_mode = _mobile_fill_mode() if (mob is not None and mob.is_mobile()) else -1
    cache_key = (raw_pos, display_size, fill_mode)
    if _scaled_mouse_raw == cache_key and _scaled_mouse_cache is not None:
        return _scaled_mouse_cache

    result = window_to_canvas(raw_pos[0], raw_pos[1], display_size)
    _scaled_mouse_cache = result
    _scaled_mouse_raw = cache_key
    return result
