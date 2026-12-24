"""Settings store - persistent JSON-backed user preferences.

Expanded from the original 6-field store to a full settings schema covering
Display, Audio, Gameplay, Graphics, Controls, and Accessibility. The load()
function merges saved values over a default dict, so missing keys (from old
save files) always fall back to sane defaults - no migration step needed.

save() merges the caller's dict over the currently loaded settings before
writing, so keys the caller doesn't know about (e.g. ambience_layers) are
never dropped. Writes are atomic via core.json_store.
"""
from pathlib import Path
import os

from core import json_store
from engine.settings import BOOL as _BOOL
from engine.settings import ENUM as _ENUM
from engine.settings import INT as _INT
from engine.settings import STR as _STR
from engine.settings import Field as _Field
from engine.settings import env_layer as _env_layer
from engine.settings import resolve as _resolve

# Mirrors save_system.ACA_SAVE_SUFFIX so the duo launcher can sandbox
# both files per process (settings_p1.json / settings_p2.json).
_SAVE_SUFFIX = os.environ.get("ACA_SAVE_SUFFIX", "")
_BASE_DIR = Path(__file__).resolve().parents[2]
try:
    from mobile import data_dir as _mobile_data_dir
    _BASE_DIR = _mobile_data_dir(_BASE_DIR)
except Exception:
    pass
SAVE_FILE = str(_BASE_DIR / ("settings%s.json" % _SAVE_SUFFIX))

# ── Default settings ──
# Every key here MUST have a default; load() only overrides keys that exist
# in the saved JSON, so adding new keys later is always backward-compatible.
_DEFAULTS = {
    # ── Display ──
    "display_mode": 0,            # 0=Windowed, 1=Fullscreen
    "resolution_idx": 0,          # index into SETTINGS_RESOLUTIONS
    "frame_rate_screen": False,   # False=60 fps, True=the screen's own rate (core.smoothing)
    "mobile_fill_mode": 0,        # 0=WIDE (16:9), 1=FULL (edge-to-edge), 2=FIT (10:7)
    "mobile_perf_hud": False,     # compact on-screen FPS / phase ms strip on mobile
    "mobile_quality": 0,          # 0=AUTO, 1=LOW, 2=MEDIUM, 3=HIGH (mobile only)
    "mobile_res_scale": 100,      # 50..100 percent internal 3D resolution scale (mobile only)
    "mobile_fps_cap": 60,         # 60 or 30 FPS battery cap (mobile only)
    "mobile_perf_mode": False,    # opt-in 2.5D -> 2D fallback in slow top-down scenes (mobile only)
    # ── Audio ──
    "master_volume": 80,
    "music_volume": 70,
    "sfx_volume": 85,
    "voice_volume": 85,
    "mute_on_focus_loss": True,
    "dynamic_music": True,        # core.score: OST in quiet stretches and fights
    # ── Gameplay ──
    "crosshair": True,
    "crosshair_size": 6,          # 3=small, 6=medium, 10=large
    "auto_reload": True,
    "aim_assist": False,
    "subtitles": True,
    "subtitle_lang": "en",        # "en"=English, "ro"=Romanian (subtitles/dialogue/objectives)
    "radio_text_size": 1,        # 0=small, 1=medium, 2=large (ui.radio)
    "radio_speaker_names": True,  # callsign plate on radio transmissions
    # ── Graphics ──
    "brightness": 50,             # 0-100, 50 = neutral
    "scanlines": True,
    "grain": True,
    "particle_density": 75,       # 0-100, scales particle counts
    "gfx_volumetrics": True,      # raymarched spot/sun god-rays
    "gfx_ssr": True,              # wet puddle & marble screen-space reflections
    "gfx_aa": True,               # edge-aware silhouette FXAA
    "gfx_shadows": True,          # real sun & spotlight shadow maps
    "gfx_camera_fx": True,        # lens rain/frost, fire heat shimmer, ADS DoF
    # ── Controls ──
    "mouse_sensitivity": 50,      # 0-100, 50 = default
    "invert_mouse": False,
    # ── Accessibility ──
    "reduced_motion": False,
    "shake_scale": 100,           # percent; scales gameplay shake + cutscene handheld (P9)
    "flash_reduction": False,     # caps full-screen white flashes (P9)
    "quality_3d": 2,              # 0=off, 1=low, 2=high, 3=ultra (P11 + Pillar 5)
    "text_speed": 1,              # 0=slow, 1=normal, 2=fast typewriter (P9)
    "ambience_layers": True,   # False = no room tone/hum/drips/gusts loops
    "colorblind_mode": 0,         # 0=off, 1=protanopia, 2=deuteranopia, 3=tritanopia
    # ── Multiplayer ──
    # The name you play under in an arena match. Deliberately NOT the lobby
    # nickname: that one is what strangers see in the GLOBAL CHAT panel next
    # to a server list, this one is what goes over your head while somebody
    # is actively trying to shoot you. Empty means "not chosen yet", and the
    # arena entry panel makes you choose one.
    "player_name": "",
    # The host's own playit.gg tunnel address (host:port), reused per room.
    "playit_address": "",
    # Optional UDP rendezvous + relay server (host:port) for short codes & 100% UDP.
    "relay_server": "",
}


_PERCENT_KEYS = {"master_volume", "music_volume", "sfx_volume", "voice_volume",
                 "brightness", "particle_density", "mouse_sensitivity", "shake_scale"}
_ENUM_VALUES = {"display_mode": (0, 1), "resolution_idx": (0, 1, 2),
                "mobile_fill_mode": (0, 1, 2), "mobile_quality": (0, 1, 2, 3),
                "mobile_fps_cap": (60, 30),
                "crosshair_size": (3, 6, 10), "colorblind_mode": (0, 1, 2, 3),
                "radio_text_size": (0, 1, 2), "text_speed": (0, 1, 2),
                "subtitle_lang": ("en", "ro"),
                "quality_3d": (0, 1, 2, 3)}
_RANGE_KEYS = {"mobile_res_scale": (50, 100)}

# RPE6 P9: the typed schema (engine.settings) the normaliser runs on.
_SCHEMA = []
for _key, _default in _DEFAULTS.items():
    if _key in _ENUM_VALUES:
        _SCHEMA.append(_Field(_key, _ENUM, _default, "settings", values=_ENUM_VALUES[_key]))
    elif _key in _RANGE_KEYS:
        _lo, _hi = _RANGE_KEYS[_key]
        _SCHEMA.append(_Field(_key, _INT, _default, "settings", minimum=_lo, maximum=_hi))
    elif _key in _PERCENT_KEYS:
        _SCHEMA.append(_Field(_key, _INT, _default, "settings", minimum=0, maximum=100))
    elif isinstance(_default, bool):
        _SCHEMA.append(_Field(_key, _BOOL, _default, "settings"))
    elif isinstance(_default, int):
        _SCHEMA.append(_Field(_key, _INT, _default, "settings"))
    elif isinstance(_default, str):
        _SCHEMA.append(_Field(_key, _STR, _default, "settings"))


def _normalize(values):
    """Validate known preferences while preserving unrelated/forward-version keys."""
    resolved, _problems = _resolve(_SCHEMA, values)
    return resolved


# Mobile-tuned graphics/control defaults applied on Android (and Mobile Preview
# for keys not explicitly overridden) without mutating desktop PC defaults.
# quality_3d=1 raises 3D cutscenes & M6-M8 internal resolution from 0.48-0.60x
# to crisp 0.75x while heavy shader FX stay off and topdown3d stays in fast 2D
# when OpenGL is absent.
_MOBILE_DEFAULTS = {
    "quality_3d": 1,
    "particle_density": 50,
    "gfx_volumetrics": False,
    "gfx_ssr": False,
    "gfx_aa": False,
    "gfx_shadows": False,
    "gfx_camera_fx": False,
    "scanlines": False,
    "grain": False,
    "aim_assist": True,
    "mobile_fill_mode": 2,
}


def load():
    """Load a complete validated profile, falling back to defaults or backup.

    Layers (RPE6 §6.18): schema defaults < (mobile preset) < settings file < ACARISTAN_* env.
    """
    saved = json_store.load_with_backup(SAVE_FILE, dict)
    layers = []
    try:
        from mobile import is_android as _is_android, is_mobile_preview as _is_mob_prev
        if _is_android():
            layers.append(_MOBILE_DEFAULTS)
            layers.append(saved if isinstance(saved, dict) else {})
        elif _is_mob_prev():
            # In desktop preview, apply mobile graphics presets over PC settings
            # in memory so previewing never requires editing PC settings.json.
            layers.append(saved if isinstance(saved, dict) else {})
            layers.append(_MOBILE_DEFAULTS)
        else:
            layers.append(saved if isinstance(saved, dict) else {})
    except Exception:
        layers.append(saved if isinstance(saved, dict) else {})
    layers.append(_env_layer(_SCHEMA, os.environ))
    resolved, _problems = _resolve(_SCHEMA, *layers)
    return resolved


def save(settings_dict):
    """Merge and write atomically. Return True only after the commit succeeds."""
    try:
        merged = load()
        merged.update(settings_dict)
        json_store.atomic_write(SAVE_FILE, _normalize(merged))
        return True
    except Exception as e:
        print(f"Settings save failed: {e}")
        # An incomplete temporary file is not a saved profile.
        try:
            Path(SAVE_FILE + ".tmp").unlink(missing_ok=True)
        except OSError:
            pass
        return False


# Generous against the protocol's own cap (net/protocol.MAX_NAME_CHARS) so a
# legitimate name is never truncated by the store, but short enough that a
# hand-edited settings file cannot put a paragraph over somebody's head. The
# protocol sanitizes again on the way onto the wire; this bound is about the
# file, not the network.
PLAYER_NAME_MAX = 64
# Two tunnel addresses ("TCP+UDP") on free playit accounts.
PLAYIT_ADDRESS_MAX = 128


def player_name():
    """The remembered arena name, or '' when the player has not chosen one."""
    value = load().get("player_name", "")
    if not isinstance(value, str):
        return ""
    return value.strip()[:PLAYER_NAME_MAX]


def playit_address():
    """The host's remembered playit.gg tunnel address, or ''."""
    value = load().get("playit_address", "")
    return value.strip()[:PLAYIT_ADDRESS_MAX] if isinstance(value, str) else ""


def set_playit_address(text):
    """Remember the playit.gg address for the next room. Never raises."""
    try:
        save({"playit_address": str(text or "").strip()[:PLAYIT_ADDRESS_MAX]})
    except Exception as e:
        print(f"playit address save failed: {e}")


def relay_server():
    """Optional UDP rendezvous + relay endpoint (host:port), or ''."""
    value = load().get("relay_server", "")
    return value.strip()[:PLAYIT_ADDRESS_MAX] if isinstance(value, str) else ""


def set_relay_server(text):
    """Remember the UDP relay server endpoint. Never raises."""
    try:
        save({"relay_server": str(text or "").strip()[:PLAYIT_ADDRESS_MAX]})
    except Exception as e:
        print(f"relay server save failed: {e}")


def set_player_name(name):
    """Remember *name* for the next session. Never raises.

    Returns what was actually stored, or '' if the write failed, so the
    caller can keep showing the typed value rather than pretending it saved.
    """
    try:
        value = str(name or "").strip()[:PLAYER_NAME_MAX]
        save({"player_name": value})
        return value
    except Exception as e:
        print(f"Player name save failed: {e}")
        return ""
