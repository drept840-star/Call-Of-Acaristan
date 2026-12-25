import os
import random
from engine.core import LEGACY_RNG as _rng_legacy  # RPE6 R6: named 'legacy' rng stream
import sys
import math
import pygame
from core import config
from core.config import (C_KRAP_BLUE, C_ORANGE, C_VASILE, GRAIN_VARIANTS, HEIGHT, LETTER_H, TILE_SIZE, WIDTH, audio, clock, draw_letterbox, draw_rain, draw_scanlines, draw_vignette, font_btn, font_dialogue, font_location, font_prompt, font_terminal, font_terminal_small, font_title, get_mouse_pressed, get_scaled_mouse, grain_frame, grain_idx, present, screen)
from audio import voice  # VO stop/pause on skip, pause menu, quit
from core.state import STATE
import ui as menu
from ui import mp as menu_mp  # DM-input state owner (menu._dm_input would shadow the shim)
from ui.widgets import _classification_font
from ui import kit as _kit
from core import game_core as gc
from core import profile_store
from core import save_system
from core import settings_store
from core.user_settings import SETTINGS
from core.fsm import GameState, GameStateManager
from core.level_editor import LevelEditor
from core.console import Console
from core import interactions
from core import ambience
from core import score
from core import mission_meta as _mission_meta
from core.dev_jumps import DEV_JUMPS, is_dev_mode, jump_flag
from core import fixedstep as _fixedstep
from engine.core import now_ms as _now_ms  # RPE6 B-001 timebase
try:  # RPE6 Phase 0 dev-only recorder; never let it block startup
    from tools import input_recorder as _input_recorder
except Exception:  # noqa: BLE001
    class _input_recorder:  # noqa: N801 - inert stand-in
        enabled = staticmethod(lambda: False)
        record = staticmethod(lambda *a, **k: None)
# Arena match runtime. One process-wide instance, like STATE: it owns a
# socket, so there must never be two of them. The multiplayer screen
# delegates to it whenever it is open, and the browser underneath is
# bypassed entirely while a match is running.
from ui.match_screen import MatchScreen as _MatchScreen
_match_screen = _MatchScreen()
# The Outfitter. Same one-instance rule as the match screen: it is the only
# thing that writes the wallet, and two of them could each hold a stale view of
# the balance and spend the same Acaribucks twice.
from ui.shop import ShopScreen as _ShopScreen
_shop_screen = _ShopScreen()
# NOTE: An earlier unified-render experiment (render_pipeline /
# game_renderer / game_draw_unified) was removed as dead code: it was never
# wired into the GAME state's render path, which routes via
# game_core.game_draw() to the per-mission game_draw() functions.

# ─────────────────────────────────────────────
# STATE
# ─────────────────────────────────────────────
gsm = GameStateManager()

# NOTE on the old FSM bridge: an earlier version of fsm.py stored states in
# `self._states` and exposed only names (strings), so acaristan.py monkey-
# patched a `.current` property onto the class to reach the live state object.
# fsm.py has since been refactored: it now stores states in `self.states` and
# sets `self.current` (the live state object) natively in __init__ /
# transition(). That monkey-patch is obsolete and actively harmful - its
# `hasattr(GameStateManager, 'current')` guard is False at the *class* level
# (because `current` is an instance attribute, not a class attribute), so the
# patch would overwrite the real `.current` with a property reading the
# non-existent `self._states`, causing AttributeError on the first transition.
# Do not re-add it.

mission_complete_timer = 0
mission_complete_fade = 0

# Cosmetic transition / briefing screens
briefing_timer = 0
briefing_kind = "warehouse"
BRIEFING_DURATION = 360

# Multiplayer easter egg
mp_state = "browser"
mp_timer = 0
mp_selected = -1
mp_kick_msg = ""
menu_notice = ""
menu_notice_timer = 0
_slot_rects = []
_slot_focus = 0
slot_select_purpose = "new"
_last_briefing_title_chars = 0

_cutscene_fog = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
_cutscene_fog.fill((18, 22, 30, 60))
_cutscene_top_fog = pygame.Surface((WIDTH, HEIGHT // 2), pygame.SRCALPHA)
for _i in range(HEIGHT // 2):
    _a = int(80 * (1 - _i / (HEIGHT // 2)))
    pygame.draw.line(_cutscene_top_fog, (20, 25, 35, _a), (0, _i), (WIDTH, _i))

TEXT_SPEED = 4


def _text_speed_interval():
    """Frames per typed cutscene character (text_speed setting; TEXT_SPEED at 1.0x)."""
    try:
        from core.user_settings import SETTINGS as _us
        return max(1, int(round(TEXT_SPEED / max(0.1, _us.text_speed_mul))))
    except Exception:
        return TEXT_SPEED
_fade_surf = pygame.Surface((WIDTH, HEIGHT))

_pause_dim_overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
_pause_dim_overlay.fill((0, 0, 0, 180))

# Settings - loaded from settings_store
_settings = settings_store.load()

from game import input_adapter as _input_adapter  # RPE6 P9 (after settings load use)
_input_adapter.load_bindings(_settings.get("bindings"))

STATE.reduced_motion = _settings["reduced_motion"]
STATE.flash_reduction = _settings["flash_reduction"]   # RPE6 P9 live mirror for painters
shake_scale = _settings["shake_scale"]
flash_reduction = _settings["flash_reduction"]
text_speed = _settings["text_speed"]
display_mode = _settings["display_mode"]
res_idx = _settings["resolution_idx"]
mobile_fill_mode = _settings["mobile_fill_mode"]
mobile_perf_hud = _settings["mobile_perf_hud"]
mobile_quality = _settings["mobile_quality"]
mobile_res_scale = _settings["mobile_res_scale"]
mobile_fps_cap = _settings["mobile_fps_cap"]
frame_rate_screen = _settings["frame_rate_screen"]
mobile_perf_mode = _settings["mobile_perf_mode"]
master_volume = _settings["master_volume"]
music_volume = _settings["music_volume"]
sfx_volume = _settings["sfx_volume"]
voice_volume = _settings["voice_volume"]
mute_on_focus_loss = _settings["mute_on_focus_loss"]
dynamic_music = _settings["dynamic_music"]
score.enabled = dynamic_music
crosshair = _settings["crosshair"]
crosshair_size = _settings["crosshair_size"]
auto_reload = _settings["auto_reload"]
aim_assist = _settings["aim_assist"]
subtitles = _settings["subtitles"]
subtitle_lang = _settings["subtitle_lang"]
radio_text_size = _settings["radio_text_size"]
radio_speaker_names = _settings["radio_speaker_names"]
brightness = _settings["brightness"]
scanlines_enabled = _settings["scanlines"]
grain_enabled = _settings["grain"]
particle_density = _settings["particle_density"]
mouse_sensitivity = _settings["mouse_sensitivity"]
invert_mouse = _settings["invert_mouse"]
colorblind_mode = _settings["colorblind_mode"]
quality_3d = _settings["quality_3d"]
gfx_volumetrics = _settings["gfx_volumetrics"]
gfx_ssr = _settings["gfx_ssr"]
gfx_aa = _settings["gfx_aa"]
gfx_shadows = _settings["gfx_shadows"]
gfx_camera_fx = _settings["gfx_camera_fx"]

settings_active_tab = 0
settings_jump_group = 0
_binding_capture = None   # RPE6 P9: action awaiting a keypress in CONTROLS, or None
_settings_return_to = "MENU"
_settings_saved = None
_settings_status = "CONFIG SYNCED"
_settings_save_failed = False
_settings_drag_bar = None
# Where BACK leaves you. The Outfitter is reached from the multiplayer screen,
# and dropping the player on the main menu from there would mean re-navigating
# the whole way back to a match. "MENU" is only the fallback for a transition
# that did not come through that button. Same trick as _settings_return_to.
_shop_return_to = "MENU"

# Tracks last camera position for states that freeze the game frame
# (PAUSED, DEATH, NOTEBOOK_INSPECT, SETTINGS-from-pause).
_frozen_cx = 0
_frozen_cy = 0
_prev_frozen_cx = 0
_prev_frozen_cy = 0
_cam_interp_ready = False


def _current_settings_dict():
    return {
        "display_mode": display_mode,
        "resolution_idx": res_idx,
        "mobile_fill_mode": mobile_fill_mode,
        "mobile_perf_hud": mobile_perf_hud,
        "mobile_quality": mobile_quality,
        "mobile_res_scale": mobile_res_scale,
        "mobile_fps_cap": mobile_fps_cap,
        "frame_rate_screen": frame_rate_screen,
        "mobile_perf_mode": mobile_perf_mode,
        "master_volume": master_volume,
        "music_volume": music_volume,
        "sfx_volume": sfx_volume,
        "voice_volume": voice_volume,
        "mute_on_focus_loss": mute_on_focus_loss,
        "dynamic_music": dynamic_music,
        "crosshair": crosshair,
        "crosshair_size": crosshair_size,
        "auto_reload": auto_reload,
        "aim_assist": aim_assist,
        "subtitles": subtitles,
        "subtitle_lang": subtitle_lang,
        "radio_text_size": radio_text_size,
        "radio_speaker_names": radio_speaker_names,
        "brightness": brightness,
        "scanlines": scanlines_enabled,
        "grain": grain_enabled,
        "particle_density": particle_density,
        "mouse_sensitivity": mouse_sensitivity,
        "invert_mouse": invert_mouse,
        "reduced_motion": STATE.reduced_motion,
        "shake_scale": shake_scale,
        "flash_reduction": flash_reduction,
        "text_speed": text_speed,
        "colorblind_mode": colorblind_mode,
        "quality_3d": quality_3d,
        "gfx_volumetrics": gfx_volumetrics,
        "gfx_ssr": gfx_ssr,
        "gfx_aa": gfx_aa,
        "gfx_shadows": gfx_shadows,
        "gfx_camera_fx": gfx_camera_fx,
        "bindings": _input_adapter.bindings_dict(),   # RPE6 P9: non-default bindings only
    }


def _apply_audio_settings():
    audio.set_master_volume(master_volume)
    audio.set_music_scale(music_volume / 70.0)   # 70 (default) = each track's authored level
    audio.set_sfx_volume(sfx_volume / 100.0)
    voice.sync_volume()


def _push_live_settings():
    prev_q = getattr(SETTINGS, "quality_3d", None)
    prev_pm = getattr(SETTINGS, "mobile_perf_mode", False)
    SETTINGS.push_from_raw(_current_settings_dict())
    if (
        (prev_q is not None and getattr(SETTINGS, "quality_3d", None) != prev_q)
        or (prev_pm and not getattr(SETTINGS, "mobile_perf_mode", False))
    ):
        try:
            from game import topdown3d as _td_set
            _td_set.reset_perf_fallback()
        except Exception:
            pass
    try:
        from game import perf_governor as _pg_set
        _pg_set.governor().sync_quality_preset()
    except Exception:
        pass
    _pacer_ref = globals().get("_pacer")
    if _pacer_ref is not None:
        try:
            from mobile import is_mobile as _is_mob_p
            _pacer_ref.set_target_fps(SETTINGS.mobile_fps_cap if _is_mob_p() else 60)
        except Exception:
            pass
    from ui import radio as _radio_ui
    _radio_ui.apply_settings(_current_settings_dict())
    from core import subtitles_i18n as _sub_i18n
    _sub_i18n.set_language(subtitle_lang)
    _apply_audio_settings()


def _persist_settings():
    global _settings_saved, _settings_status, _settings_save_failed
    current = _current_settings_dict()
    _push_live_settings()
    if current == _settings_saved:
        return True
    if not settings_store.save(current):
        _settings_save_failed = True
        _settings_status = "SAVE FAILED / CHECK FILE ACCESS, THEN RETRY APPLY"
        return False
    _settings_saved = dict(current)
    _settings_save_failed = False
    _settings_status = "CONFIG SAVED / LOCAL PROFILE"
    return True


def _preview_settings():
    global _settings_status, _settings_save_failed
    _push_live_settings()
    _settings_save_failed = False
    _settings_status = ("UNSAVED CHANGES / LIVE PREVIEW" if
                        _current_settings_dict() != _settings_saved else "CONFIG SYNCED")


_settings_saved = _current_settings_dict()
_push_live_settings()
if pygame.mixer.get_init():
    voice.warm()

_bright_dark = pygame.Surface((WIDTH, HEIGHT))
_bright_dark.fill((0, 0, 0))
_bright_light = pygame.Surface((WIDTH, HEIGHT))
_bright_light.fill((255, 245, 220))
try:
    if pygame.display.get_surface() is not None:
        _bright_dark = _bright_dark.convert()
        _bright_light = _bright_light.convert()
except Exception:
    pass


def _advance_grain():
    global grain_frame, grain_idx
    if not SETTINGS.film_grain or os.environ.get("ACA_FAST_2D", "").strip() == "1":
        return None
    grain_frame += 1
    if grain_frame >= 3:
        grain_frame = 0
        grain_idx = (grain_idx + 1) % len(GRAIN_VARIANTS)
    return GRAIN_VARIANTS[grain_idx]


# Hang watchdog: a frozen main loop (Windows "not responding") leaves no
# Python traceback, so the crash handler never sees it. Calling
# faulthandler.dump_traceback_later() on every frame (60x/s) contends on the
# C watchdog mutex and causes 16-50 ms frame spikes on Windows. Instead, the
# main loop bumps a lock-free integer heartbeat once per frame (~0.1 us) and a
# single daemon thread re-arms faulthandler every ~4 s while the heartbeat
# advances; if the main loop freezes (in Python OR holding the GIL in C),
# faulthandler's GIL-free C timer fires and dumps all stacks to
# crash_reports/hang-*.txt. An empty file is removed on a clean exit.
HANG_WATCH_S = 10
_hang_file = None
_hang_beat = 0
_hang_stop = None
_hang_thread = None


def _hang_watch_loop(stop_ev, fh):
    import faulthandler
    last_beat = -1
    interval = max(1.0, HANG_WATCH_S * 0.4)
    faulthandler.dump_traceback_later(HANG_WATCH_S, repeat=True, file=fh)
    while not stop_ev.wait(interval):
        beat = _hang_beat
        if beat != last_beat:
            last_beat = beat
            faulthandler.dump_traceback_later(HANG_WATCH_S, repeat=True, file=fh)


def _hang_watch():
    global _hang_file, _hang_beat, _hang_stop, _hang_thread
    try:
        from mobile import is_android as _is_android_hw
        if _is_android_hw():
            return
    except Exception:
        pass
    _hang_beat += 1
    if _hang_file is None:
        import os as _os_h, threading as _thr_h, time as _time_h
        _os_h.makedirs("crash_reports", exist_ok=True)
        _hang_file = open(_os_h.path.join(
            "crash_reports", _time_h.strftime("hang-%Y%m%d-%H%M%S.txt")), "w")
        _hang_stop = _thr_h.Event()
        _hang_thread = _thr_h.Thread(
            target=_hang_watch_loop, args=(_hang_stop, _hang_file),
            name="hang-watch", daemon=True)
        _hang_thread.start()


def _hang_watch_close():
    global _hang_file, _hang_stop, _hang_thread
    if _hang_file is None and _hang_thread is None:
        return
    import faulthandler, os as _os_h
    if _hang_stop is not None:
        _hang_stop.set()
    if _hang_thread is not None:
        _hang_thread.join(timeout=0.05)
        _hang_thread = None
    _hang_stop = None
    faulthandler.cancel_dump_traceback_later()
    if _hang_file is not None:
        name = _hang_file.name
        _hang_file.close()
        _hang_file = None
        if _os_h.path.exists(name) and _os_h.path.getsize(name) == 0:
            _os_h.remove(name)


def _apply_postprocess():
    b = SETTINGS.brightness
    if abs(b - 1.0) < 0.01:
        return
    if b < 1.0:
        alpha = int((1.0 - b) * 255)
        _bright_dark.set_alpha(alpha)
        screen.blit(_bright_dark, (0, 0))
    else:
        alpha = int(min(1.0, (b - 1.0)) * 120)
        _bright_light.set_alpha(alpha)
        screen.blit(_bright_light, (0, 0), special_flags=pygame.BLEND_RGB_ADD)


def _present_frame():
    """Present the 1000x700 canvas to the OS window, aspect locked.

    Thin wrapper: the letterbox math, the cached scale target and the bar
    repaint live in core.config.present(), one implementation shared with
    get_scaled_mouse() so the pointer and the picture agree everywhere --
    this loop, and the mission-local debug loops that present directly.
    """
    present()


def handle_settings_event(event):
    global settings_active_tab, settings_jump_group, _settings_drag_bar, _binding_capture
    global display_mode, res_idx, mobile_fill_mode, mobile_perf_hud
    global mobile_quality, mobile_res_scale, mobile_fps_cap, mobile_perf_mode, frame_rate_screen
    global _settings_status, _settings_save_failed
    global master_volume, music_volume, sfx_volume, voice_volume, mute_on_focus_loss, dynamic_music
    global crosshair, crosshair_size, auto_reload, aim_assist, subtitles, subtitle_lang
    global radio_text_size, radio_speaker_names
    global brightness, scanlines_enabled, grain_enabled, particle_density
    global mouse_sensitivity, invert_mouse, colorblind_mode
    global shake_scale, flash_reduction, text_speed, quality_3d
    global gfx_volumetrics, gfx_ssr, gfx_aa, gfx_shadows, gfx_camera_fx

    if event.type == pygame.KEYDOWN:
        if _binding_capture is not None:
            if event.key != pygame.K_ESCAPE:   # ESC cancels capture
                _input_adapter.set_binding(_binding_capture, pygame.key.name(event.key))
            _binding_capture = None
            _preview_settings()
            return None
        if event.key == pygame.K_TAB:
            delta = -1 if getattr(event, "mod", 0) & pygame.KMOD_SHIFT else 1
            settings_active_tab = (settings_active_tab + delta) % len(menu.SETTINGS_TABS)
            _settings_drag_bar = None
        elif pygame.K_1 <= event.key < pygame.K_1 + len(menu.SETTINGS_TABS):
            settings_active_tab = event.key - pygame.K_1
            _settings_drag_bar = None
        elif event.key == pygame.K_s and getattr(event, "mod", 0) & pygame.KMOD_CTRL:
            _persist_settings()
        return None

    mp = get_scaled_mouse()
    slider_specs = {
        1: [(menu.settings_master_bar_rect, "master_volume"),
            (menu.settings_music_bar_rect, "music_volume"),
            (menu.settings_sfx_bar_rect, "sfx_volume"),
            (menu.settings_voice_bar_rect, "voice_volume")],
        3: [(menu.settings_brightness_bar, "brightness"),
            (menu.settings_particles_bar, "particle_density")],
    }
    try:
        from mobile import is_mobile as _is_mob_sl
        if _is_mob_sl():
            slider_specs[0] = [(menu.settings_mobile_res_bar, "mobile_res_scale")]
            slider_specs[4] = [(menu.settings_mouse_sens_bar, "mouse_sensitivity")]
    except Exception:
        pass
    if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
        _settings_drag_bar = None
        return None
    if event.type == pygame.MOUSEMOTION:
        if _settings_drag_bar is not None and getattr(event, "buttons", (0, 0, 0))[0]:
            rect, key = _settings_drag_bar
            raw_pct = max(0, min(100, round((mp[0] - rect.x) * 100 / (rect.width - 1))))
            if key == "mobile_res_scale":
                globals()[key] = max(50, min(100, int(round(raw_pct / 5.0) * 5)))
            else:
                globals()[key] = raw_pct
            _preview_settings()
        else:
            _settings_drag_bar = None
        return None
    if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
        return None

    if menu.settings_apply_btn.rect.collidepoint(mp):
        _settings_drag_bar = None
        if _persist_settings():
            audio.play("menu_click", volume=0.5)
            return "apply"
        return None

    if menu.settings_back_btn.rect.collidepoint(mp):
        _settings_drag_bar = None
        _persist_settings()
        return "back"

    for rect, key in slider_specs.get(settings_active_tab, []):
        if rect.inflate(0, 24).collidepoint(mp):
            _settings_drag_bar = (rect, key)
            raw_pct = max(0, min(100, round((mp[0] - rect.x) * 100 / (rect.width - 1))))
            if key == "mobile_res_scale":
                globals()[key] = max(50, min(100, int(round(raw_pct / 5.0) * 5)))
            else:
                globals()[key] = raw_pct
            _preview_settings()
            return None

    for i, rect in enumerate(menu.settings_tab_rects):
        if rect.collidepoint(mp):
            _settings_drag_bar = None
            settings_active_tab = i
            audio.play("menu_click", volume=0.4)
            return None

    def _bar_value(bar_rect):
        t = (mp[0] - bar_rect.x) / bar_rect.width
        return max(0, min(100, int(t * 100)))

    step = 5

    if settings_active_tab == 0:
        mode_changed = False
        mob_changed = False
        _is_mob_s = False
        try:
            from mobile import is_mobile as _is_mob_set
            _is_mob_s = _is_mob_set()
        except Exception:
            pass
        if _is_mob_s:
            if menu.settings_mobile_fill_left.collidepoint(mp):
                mobile_fill_mode = (mobile_fill_mode - 1) % len(menu.MOBILE_FILL_LABELS)
                mob_changed = True
            elif menu.settings_mobile_fill_right.collidepoint(mp):
                mobile_fill_mode = (mobile_fill_mode + 1) % len(menu.MOBILE_FILL_LABELS)
                mob_changed = True
            elif menu.settings_mobile_quality_left.collidepoint(mp):
                mobile_quality = (mobile_quality - 1) % len(menu.MOBILE_QUALITY_LABELS)
                mob_changed = True
            elif menu.settings_mobile_quality_right.collidepoint(mp):
                mobile_quality = (mobile_quality + 1) % len(menu.MOBILE_QUALITY_LABELS)
                mob_changed = True
            elif menu.settings_mobile_res_left.collidepoint(mp):
                mobile_res_scale = max(50, mobile_res_scale - 5)
                mob_changed = True
            elif menu.settings_mobile_res_right.collidepoint(mp):
                mobile_res_scale = min(100, mobile_res_scale + 5)
                mob_changed = True
            elif menu.settings_mobile_fps_left.collidepoint(mp) or menu.settings_mobile_fps_right.collidepoint(mp):
                mobile_fps_cap = 30 if mobile_fps_cap >= 60 else 60
                mob_changed = True
            elif menu.settings_mobile_perf_mode_rect.collidepoint(mp):
                mobile_perf_mode = not mobile_perf_mode
                mob_changed = True
            elif menu.settings_mobile_perf_rect.collidepoint(mp):
                mobile_perf_hud = not mobile_perf_hud
                mob_changed = True
            elif menu.settings_mobile_diag_btn.collidepoint(mp):
                try:
                    from mobile import diagnostics as _mob_diag
                    _disp = pygame.display.get_surface()
                    _dsz = _disp.get_size() if _disp is not None else None
                    _rep = _mob_diag.export_report(display_size=_dsz)
                    _settings_save_failed = False
                    _settings_status = f"REPORT SAVED: {_rep.name}"
                except Exception as _de:
                    _settings_save_failed = True
                    _settings_status = f"REPORT FAILED: {_de}"
                audio.play("menu_click", volume=0.4)
        else:
            if menu.settings_display_left_rect.collidepoint(mp):
                display_mode = (display_mode - 1) % len(menu.DISPLAY_MODES)
                mode_changed = True
            elif menu.settings_display_right_rect.collidepoint(mp):
                display_mode = (display_mode + 1) % len(menu.DISPLAY_MODES)
                mode_changed = True
            elif menu.settings_frame_rate_left.collidepoint(mp) or menu.settings_frame_rate_right.collidepoint(mp):
                frame_rate_screen = not frame_rate_screen
                mob_changed = True
        if mode_changed or mob_changed:
            if mode_changed:
                apply_display_mode(display_mode, menu.SETTINGS_RESOLUTIONS[res_idx])
            if mob_changed:
                config.reset_present_cache()
            _preview_settings()
            audio.play("menu_click", volume=0.4)

    elif settings_active_tab == 1:
        changed = False
        if menu.settings_master_left_rect.collidepoint(mp):
            master_volume = max(0, master_volume - step); changed = True
        elif menu.settings_master_right_rect.collidepoint(mp):
            master_volume = min(100, master_volume + step); changed = True
        elif menu.settings_master_bar_rect.collidepoint(mp):
            master_volume = _bar_value(menu.settings_master_bar_rect); changed = True
        elif menu.settings_music_left_rect.collidepoint(mp):
            music_volume = max(0, music_volume - step); changed = True
        elif menu.settings_music_right_rect.collidepoint(mp):
            music_volume = min(100, music_volume + step); changed = True
        elif menu.settings_music_bar_rect.collidepoint(mp):
            music_volume = _bar_value(menu.settings_music_bar_rect); changed = True
        elif menu.settings_sfx_left_rect.collidepoint(mp):
            sfx_volume = max(0, sfx_volume - step); changed = True
        elif menu.settings_sfx_right_rect.collidepoint(mp):
            sfx_volume = min(100, sfx_volume + step); changed = True
        elif menu.settings_sfx_bar_rect.collidepoint(mp):
            sfx_volume = _bar_value(menu.settings_sfx_bar_rect); changed = True
        elif menu.settings_voice_left_rect.collidepoint(mp):
            voice_volume = max(0, voice_volume - step); changed = True
        elif menu.settings_voice_right_rect.collidepoint(mp):
            voice_volume = min(100, voice_volume + step); changed = True
        elif menu.settings_voice_bar_rect.collidepoint(mp):
            voice_volume = _bar_value(menu.settings_voice_bar_rect); changed = True
        elif menu.settings_mute_rect.collidepoint(mp):
            mute_on_focus_loss = not mute_on_focus_loss; changed = True
        elif menu.settings_dyn_music_rect.collidepoint(mp):
            dynamic_music = not dynamic_music
            score.enabled = dynamic_music; changed = True
        if changed:
            _preview_settings()
            audio.play("menu_click", volume=0.3)

    elif settings_active_tab == 2:
        changed = False
        if menu.settings_crosshair_rect.collidepoint(mp):
            crosshair = not crosshair; changed = True
        elif menu.settings_crosshair_size_left.collidepoint(mp):
            idx = menu.CROSSHAIR_SIZES.index(crosshair_size) if crosshair_size in menu.CROSSHAIR_SIZES else 1
            crosshair_size = menu.CROSSHAIR_SIZES[(idx - 1) % len(menu.CROSSHAIR_SIZES)]; changed = True
        elif menu.settings_crosshair_size_right.collidepoint(mp):
            idx = menu.CROSSHAIR_SIZES.index(crosshair_size) if crosshair_size in menu.CROSSHAIR_SIZES else 1
            crosshair_size = menu.CROSSHAIR_SIZES[(idx + 1) % len(menu.CROSSHAIR_SIZES)]; changed = True
        elif menu.settings_auto_reload_rect.collidepoint(mp):
            auto_reload = not auto_reload; changed = True
        elif menu.settings_aim_assist_rect.collidepoint(mp):
            aim_assist = not aim_assist; changed = True
        elif menu.settings_subtitles_rect.collidepoint(mp):
            subtitles = not subtitles; changed = True
        elif menu.settings_text_speed_left.collidepoint(mp):
            text_speed = (text_speed - 1) % 3; changed = True
        elif menu.settings_text_speed_right.collidepoint(mp):
            text_speed = (text_speed + 1) % 3; changed = True
        elif menu.settings_subtitle_lang_left.collidepoint(mp):
            _li = menu.SUBTITLE_LANG_CODES.index(subtitle_lang) if subtitle_lang in menu.SUBTITLE_LANG_CODES else 0
            subtitle_lang = menu.SUBTITLE_LANG_CODES[(_li - 1) % len(menu.SUBTITLE_LANG_CODES)]; changed = True
        elif menu.settings_subtitle_lang_right.collidepoint(mp):
            _li = menu.SUBTITLE_LANG_CODES.index(subtitle_lang) if subtitle_lang in menu.SUBTITLE_LANG_CODES else 0
            subtitle_lang = menu.SUBTITLE_LANG_CODES[(_li + 1) % len(menu.SUBTITLE_LANG_CODES)]; changed = True
        if changed:
            _preview_settings()
            audio.play("menu_click", volume=0.3)

    elif settings_active_tab == 3:
        changed = False
        if menu.settings_brightness_left.collidepoint(mp):
            brightness = max(0, brightness - step); changed = True
        elif menu.settings_brightness_right.collidepoint(mp):
            brightness = min(100, brightness + step); changed = True
        elif menu.settings_brightness_bar.collidepoint(mp):
            brightness = _bar_value(menu.settings_brightness_bar); changed = True
        elif menu.settings_scanlines_rect.collidepoint(mp):
            scanlines_enabled = not scanlines_enabled; changed = True
        elif menu.settings_grain_rect.collidepoint(mp):
            grain_enabled = not grain_enabled; changed = True
        elif menu.settings_particles_left.collidepoint(mp):
            particle_density = max(0, particle_density - step); changed = True
        elif menu.settings_particles_right.collidepoint(mp):
            particle_density = min(100, particle_density + step); changed = True
        elif menu.settings_particles_bar.collidepoint(mp):
            particle_density = _bar_value(menu.settings_particles_bar); changed = True
        elif menu.settings_quality_3d_left.collidepoint(mp):
            quality_3d = max(0, quality_3d - 1); changed = True
        elif menu.settings_quality_3d_right.collidepoint(mp):
            quality_3d = min(3, quality_3d + 1); changed = True
        else:
            _is_mob_tab3 = False
            try:
                from mobile import is_mobile as _is_mob_tab3_fn
                _is_mob_tab3 = _is_mob_tab3_fn()
            except Exception:
                pass
            if not _is_mob_tab3:
                if menu.settings_gfx_volumetrics_rect.collidepoint(mp):
                    gfx_volumetrics = not gfx_volumetrics; changed = True
                elif menu.settings_gfx_ssr_rect.collidepoint(mp):
                    gfx_ssr = not gfx_ssr; changed = True
                elif menu.settings_gfx_aa_rect.collidepoint(mp):
                    gfx_aa = not gfx_aa; changed = True
                elif menu.settings_gfx_shadows_rect.collidepoint(mp):
                    gfx_shadows = not gfx_shadows; changed = True
                elif menu.settings_gfx_camera_fx_rect.collidepoint(mp):
                    gfx_camera_fx = not gfx_camera_fx; changed = True
        if changed:
            _preview_settings()
            audio.play("menu_click", volume=0.3)

    elif settings_active_tab == 4:
        changed = False
        _is_mob_tab4 = False
        try:
            from mobile import is_mobile as _is_mob_tab4_fn
            _is_mob_tab4 = _is_mob_tab4_fn()
        except Exception:
            pass
        if _is_mob_tab4:
            if menu.settings_mouse_sens_left.collidepoint(mp):
                mouse_sensitivity = max(10, mouse_sensitivity - step); changed = True
            elif menu.settings_mouse_sens_right.collidepoint(mp):
                mouse_sensitivity = min(100, mouse_sensitivity + step); changed = True
            elif menu.settings_mouse_sens_bar.collidepoint(mp):
                mouse_sensitivity = max(10, _bar_value(menu.settings_mouse_sens_bar)); changed = True
            elif menu.settings_mobile_aim_assist_rect.collidepoint(mp):
                aim_assist = not aim_assist; changed = True
        else:
            for action, rect in menu.settings_binding_rects.items():
                if rect.collidepoint(mp):
                    _binding_capture = action
                    changed = True
                    break
            else:
                if menu.settings_binding_reset_rect.collidepoint(mp):
                    _input_adapter.reset_bindings()
                    changed = True
        if changed:
            _preview_settings()
            audio.play("menu_click", volume=0.3)

    elif settings_active_tab == 5:
        changed = False
        if menu.settings_reduced_motion_rect.collidepoint(mp):
            STATE.reduced_motion = not STATE.reduced_motion; changed = True
        elif menu.settings_colorblind_left.collidepoint(mp):
            colorblind_mode = (colorblind_mode - 1) % len(menu.COLORBLIND_MODES); changed = True
        elif menu.settings_colorblind_right.collidepoint(mp):
            colorblind_mode = (colorblind_mode + 1) % len(menu.COLORBLIND_MODES); changed = True
        elif menu.settings_radio_size_left.collidepoint(mp):
            radio_text_size = (radio_text_size - 1) % 3; changed = True
        elif menu.settings_radio_size_right.collidepoint(mp):
            radio_text_size = (radio_text_size + 1) % 3; changed = True
        elif menu.settings_radio_names_rect.collidepoint(mp):
            radio_speaker_names = not radio_speaker_names; changed = True
        elif menu.settings_flash_rect.collidepoint(mp):
            flash_reduction = not flash_reduction
            STATE.flash_reduction = flash_reduction; changed = True
        elif menu.settings_shake_left.collidepoint(mp):
            shake_scale = max(0, shake_scale - 25); changed = True
        elif menu.settings_shake_right.collidepoint(mp):
            shake_scale = min(100, shake_scale + 25); changed = True
        if changed:
            _preview_settings()
            audio.play("menu_click", volume=0.3)

    elif settings_active_tab == 6:
        for gi, grect in enumerate(menu.settings_jump_group_rects):
            if grect.collidepoint(mp):
                settings_jump_group = gi
                audio.play("menu_click", volume=0.3)
                return None
        for jrect, jkey in menu.settings_jump_item_rects:
            if jrect.collidepoint(mp):
                if not menu.is_jump_unlocked(jkey, save_system.get_unlocked_missions()):
                    audio.play("menu_click", volume=0.15)
                    return None
                audio.play("menu_click", volume=0.5)
                if _run_settings_jump(jkey):
                    return "jumped"
                return None

    return None


def trigger_transition(target_state):
    """Fade-transition to target_state. Delegates to gsm (AEGIS FSM)."""
    gsm.trigger_transition(target_state)


# ─────────────────────────────────────────────
# CUTSCENE PLAYER (encapsulated state)
# ─────────────────────────────────────────────

# One-shot SFX cues for the Mission 3 Kill Order transition cinematic
# (scene -> (elapsed_ms, sfx, volume)); fired once per shot instance.
# Also covers the Kill Order -> Broadcast transition (same player).
KO_CUT_CUES = {
    "m3_ko_charge": ((0, "door_rattle", 0.35), (1150, "breach", 0.9)),
    "m3_ko_stairwell": ((0, "concrete_impact", 0.28),),
    "m3_ko_aperture": ((0, "elec_hum", 0.20), (1950, "bullet_snap", 0.45)),
    "m3_ko_van": ((0, "door_creak", 0.40),),
    "m3_bcast_shutter": ((0, "door_rattle", 0.35), (900, "concrete_impact", 0.50)),
    "m3_bcast_road": ((0, "wind_gust", 0.15),),
    "m3_bcast_mast": ((0, "elec_hum", 0.20),),
    "m3_bcast_onair": ((0, "radio_static", 0.25), (1200, "pa_mumble", 0.30)),
}


HOLD_SKIP_MS = 900          # films marked hold_skip


class CutscenePlayer:
    """Encapsulates all cutscene playback state.

    Replaces the 7 module-level globals that previously tracked
    active_cutscene_shots, cutscene_shot_idx, cutscene_char_idx,
    cutscene_timer, cutscene_start_time, cutscene_after,
    cutscene_transition_timer, cutscene_use_fades.
    """

    def __init__(self, shots, after_state, use_fades=True):
        self.shots = [self._normalize(s) for s in shots]
        self.after_state = after_state
        self.use_fades = use_fades
        self.shot_idx = 0
        self.char_idx = 0
        self.timer = 0
        self.start_time = _now_ms()
        self.transition_timer = 0  # >0 = fading out, <0 = fading in, 0 = none
        self.fired_cues = set()
        self._paused_at = None
        self.skip_confirm = False
        self.completed = False
        self.skip_to_end = False  # dev skip (console skip_cutscene / F7): finish now
        self.seen_ms = self.start_time  # clock at the last update
        self.skip_held_at = None  # SPACE held since (now_ms), for films marked hold_skip
        self.finale_audio = None  # optional scene-owned stems / foley channels
        self.vo = None  # (shot_idx, clip ms, radio) of the voiced caption

    @staticmethod
    def _normalize(shot):
        """Ensure all shots have text as string, not None."""
        shot = dict(shot)
        if shot.get("text") is None:
            shot["text"] = ""
        return shot

    @property
    def current_shot(self):
        if 0 <= self.shot_idx < len(self.shots):
            return self.shots[self.shot_idx]
        return None

    @property
    def is_finished(self):
        return self.shot_idx >= len(self.shots)

    @property
    def elapsed_ms(self):
        now = self._paused_at if self._paused_at is not None else _now_ms()
        return now - self.start_time

    @property
    def fade_alpha(self):
        """Black over the picture: 15 -> 8 darkens into the shot swap, which
        lands on full black at -12, and -12 -> 0 clears."""
        t = self.transition_timer
        return int(255 * (15 - t) / 7) if t > 0 else int(255 * -t / 12)

    @property
    def paused(self):
        return self._paused_at is not None

    def pause(self):
        if not self.paused:
            self._paused_at = _now_ms()

    def resume(self):
        if self.paused:
            self.start_time += _now_ms() - self._paused_at
            self._paused_at = None


# Module-level reference to the active cutscene player (or None).
active_cutscene = None


_M5_MID = {"key": None}   # key of the M5 mid-mission cutscene being played
_M6_MID = {"key": None}   # key of the M6 mid-mission cutscene being played
_M7_MID = {"key": None}   # stage token of the M7 stage film being played
_M8_MID = {"key": None}   # stage token of the M8 stage film being played

def _safe_m6_shots(shots):
    """Only hand CutscenePlayer its dict shot contract; old M6 facades may
    expose symbolic scene names until their timeline data is authored."""
    return list(shots or ()) if all(isinstance(s, dict) for s in (shots or ())) else []

def _start_m6_cutscene(shots, after_state):
    safe = _safe_m6_shots(shots)
    if safe:
        start_cutscene(safe, after_state, use_fades=True)
        if safe[0].get("hard_cut_in"):
            gsm.transition("CUTSCENE")
        else:
            trigger_transition("CUTSCENE")
        return True
    if after_state == "MISSION6":
        gc.start_mission6(preserve_timer=True)
        gsm.transition("GAME")
        pygame.mouse.set_visible(False)
    else:
        gsm.transition("MISSION_COMPLETE")
        pygame.mouse.set_visible(True)
    return False


def _m0_outro_pending():
    """RPE6 P10: Mission 0 exit reached -> play its outro timeline."""
    try:
        from missions import m0 as _m0
        return _m0.take_outro_request()
    except Exception:
        return False


def _m7_outro_pending():
    """Mission 7 exit reached -> play its outro timeline."""
    try:
        from core.state import STATE as _st7o  # lazy: app keeps STATE access local
        if getattr(_st7o, "active_mission", "") != "MISSION7":
            return False
        from missions import m7 as _m7
        return _m7.take_outro_request()
    except Exception:
        return False


def _m8_outro_pending():
    """Mission 8 last beat done -> mission complete (no outro film yet)."""
    try:
        from core.state import STATE as _st8o  # lazy: app keeps STATE access local
        if getattr(_st8o, "active_mission", "") != "MISSION8":
            return False
        from missions import m8 as _m8
        return _m8.take_outro_request()
    except Exception:
        return False


def _m5_mid_cut_key():
    """Pending M5 mid-mission cutscene key (round 2), or None."""
    from core.state import STATE as _st5  # lazy: app keeps STATE access local
    key = getattr(_st5, "request_m5_cutscene", None)
    from missions.m5.meta import M5_MID_CUTSCENES  # lazy: M5-only data
    return key if key in M5_MID_CUTSCENES else None


def _m6_mid_cut_key():
    """Pending M6 mid-mission cutscene key (the boxcar conversation), or None."""
    from core.state import STATE as _st6  # lazy: app keeps STATE access local
    key = getattr(_st6, "request_m6_cutscene", None)
    from missions.m6.meta import M6_MID_CUTSCENES  # lazy: M6-only data
    return key if key in M6_MID_CUTSCENES else None


def _m7_film_pending():
    """Pending M7 stage film (arrival / finale), one-shot; stores its token in _M7_MID."""
    from core.state import STATE as _st7  # lazy: app keeps STATE access local
    if getattr(_st7, "active_mission", "") != "MISSION7":
        return False
    from missions import m7 as _m7mod  # lazy: see _m7_outro_pending
    key = _m7mod.take_cutscene_request()
    if key is None:
        return False
    _M7_MID["key"] = key
    return True


def _m8_film_pending():
    """Pending M8 stage film (meet / friends / epilogue), one-shot; stores its token in _M8_MID."""
    from core.state import STATE as _st8  # lazy: app keeps STATE access local
    if getattr(_st8, "active_mission", "") != "MISSION8":
        return False
    from missions import m8 as _m8mod  # lazy: M8-only
    key = _m8mod.take_cutscene_request()
    if key is None:
        return False
    _M8_MID["key"] = key
    return True


# ─────────────────────────────────────────────
# Cutscene trace (ACA_CUTSCENE_TRACE=1): appends one line per cutscene-relevant
# event to build/cutscene_trace.log. Diagnosis only; zero cost when unset.
# ─────────────────────────────────────────────
def _cut_trace(event, **fields):
    import os as _os_t
    if _os_t.environ.get("ACA_CUTSCENE_TRACE", "").strip() != "1":
        return
    try:
        import os as _os_t
        if _os_t.environ.get("ACA_CUTSCENE_TRACE", "").strip() != "1":
            return
        parts = [event]
        for k, v in fields.items():
            parts.append(f"{k}={v}")
        line = f"{_now_ms()} f{gsm_frame_count} " + " ".join(parts) + "\n"
        path = _os_t.path.join(_os_t.path.dirname(_os_t.path.dirname(_os_t.path.abspath(__file__))),
                               "build", "cutscene_trace.log")
        _os_t.makedirs(_os_t.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(line)
    except Exception:
        pass


gsm_frame_count = 0

_cut_watch_state = [None, None, None]   # (player id, shot_idx, completed)


def _cut_watch():
    """Per-frame diff of the cutscene player: traces player replacement (a
    restart shows up as a new player on the same shots), shot advances and
    cutscene ends. Runs every frame; a tuple compare when tracing is off."""
    cp = active_cutscene
    key = (id(cp), cp.shot_idx if cp else None, cp.completed if cp else None)
    if key == tuple(_cut_watch_state):
        return
    prev = _cut_watch_state[0]
    _cut_watch_state[:] = [id(cp), cp.shot_idx if cp else None, cp.completed if cp else None]
    if cp is None and prev is None:
        return
    _cut_trace("player_state", idx=cp.shot_idx if cp else None,
               scene=(cp.current_shot or {}).get("scene") if cp else None,
               start=getattr(cp, "start_time", None), completed=cp.completed if cp else None,
               new_player=(prev is not None and cp is not None and id(cp) != prev))


def start_cutscene(shots, after_state, use_fades=True):
    global active_cutscene
    if active_cutscene and active_cutscene.finale_audio:
        active_cutscene.finale_audio.stop()  # replacement/replay owns fresh channels
    # Lazy synthesis is warmed before the shot clock starts: otherwise the
    # first long sound can consume the opening camera beat on slower machines.
    # The finale brings its own sound set; creating FinaleAudio registers its
    # generators, so it happens before the cue prewarm below can ask for them.
    finale_audio = None
    if any(s.get("scene") == "m5_shadow_finale" for s in shots):
        from missions.m5.finale_audio import FinaleAudio
        finale_audio = FinaleAudio(audio)
    elif any(str(s.get("scene", "")).startswith("m6_") for s in shots):
        from missions.m6.m6_audio import M6FilmAudio
        finale_audio = M6FilmAudio(audio)
    if any(str(s.get("scene", "")).startswith("m8_") for s in shots):
        from missions.m8 import m8_audio as _m8_audio  # lazy: registers the film cues' sounds
        _m8_audio.instance(audio)
    if any(s.get("scene") == "m8d_inauguration" for s in shots):
        from cutscenes import m8dutyfilms  # lazy: M8 Duty epilogue warmup
        m8dutyfilms.prepare_epilogue()
    if any(s.get("scene") == "m8_epi_title" for s in shots):
        from cutscenes import m8viaduct3d  # lazy: M8 Revenge finale viaduct warmup
        m8viaduct3d.prepare()
    for shot in shots:
        for _, name, _ in shot.get("cues", ()):
            audio.get_sound(name)
        for _, speaker, text, _ in shot.get("dialogue_events", ()):
            voice.clip_ms(speaker, text)  # scan/load takes before the actor clock
        if shot.get("scene") == "m5_shadow_finale":
            from cutscenes.m5shadow3d import prepare
            prepare()
        elif str(shot.get("scene", "")).startswith("m6_"):
            from cutscenes import m6films  # lazy: M6 set warmup
            m6films.prepare()
    # A live radio line must not talk over the scene: fade it (~120 ms),
    # squelch, drop its subtitle; critical queued lines are held for after.
    if finale_audio is not None:
        finale_audio.prepare()
    interactions.radio_cutscene_cut()
    active_cutscene = CutscenePlayer(shots, after_state, use_fades)
    active_cutscene.finale_audio = finale_audio
    gc.reset_dialogue_slide()
    _cut_trace("start_cutscene", scenes=",".join(str(s.get("scene")) for s in (shots or ())[:4]),
               after=after_state, nshots=len(shots) if shots else 0)


# ─────────────────────────────────────────────
# AMBIENCE
# ─────────────────────────────────────────────

_current_ambience = set()
MENU_MUSIC_FILE = "assets/music/ost/01_call_of_acaristan.mp3"
_menu_music_active = False
_menu_music_failed = False
MENU_MUSIC_STATES = {"MENU", "SLOT_SELECT", "SETTINGS", "SHOP", "MULTIPLAYER"}


def _set_menu_music(should_play):
    global _menu_music_active, _menu_music_failed
    if should_play:
        if not _menu_music_active and not _menu_music_failed:
            _menu_music_active = bool(audio.play_music(MENU_MUSIC_FILE, volume=0.48))
            _menu_music_failed = not _menu_music_active
        if _menu_music_failed and audio.music_name():
            audio.fade_out_music(800)    # no menu theme: a mission score must not carry on
    else:
        if _menu_music_active:
            audio.stop_music()
            _menu_music_active = False


def _play_typewriter_tick(ch, idx, volume=0.11):
    if not ch or ch.isspace():
        return
    if idx % 2 != 0 and ch not in ".!?":
        return
    try:
        audio.play("type_tick", volume=volume)
    except Exception:
        pass


_ambience_epoch = 0


def _set_ambience(sounds_to_play):
    global _current_ambience, _ambience_epoch
    ep = getattr(audio, "stop_epoch", 0)
    if ep != _ambience_epoch:            # audio.hard_stop()/stop_all() killed the loops
        _ambience_epoch = ep
        _current_ambience = set()
    for name in list(_current_ambience):
        if name not in sounds_to_play:
            audio.stop(name)
    for name in sounds_to_play:
        if name not in _current_ambience:
            audio.play(name, volume=0.3, loops=-1)
    _current_ambience = set(sounds_to_play)


# ─────────────────────────────────────────────
# DISPLAY MODE
# ─────────────────────────────────────────────

_applied_display_mode = 0


def apply_display_mode(mode, resolution_str=None):
    global display_mode, _applied_display_mode
    if mode == _applied_display_mode:
        display_mode = mode
        return True

    # `screen` is a fixed offscreen canvas (config.present() letterboxes it
    # onto the window), so a display-mode switch never invalidates any
    # module's `screen` reference -- the old rebinding dance is gone.
    try:
        from mobile import is_android as _is_android_disp
        if _is_android_disp():
            display_mode = 1
            _applied_display_mode = 1
            return True
    except Exception:
        pass
    from core import config
    if mode == 1:
        # Borderless at the desktop size; the presenter pillarboxes the
        # 1000x700 canvas inside it. Info() reports the desktop size while
        # the window is open, which is exactly what borderless takes.
        info = pygame.display.Info()
        size, flags = (info.current_w, info.current_h), pygame.FULLSCREEN
    else:
        size, flags = config.windowed_size(), pygame.RESIZABLE

    try:
        pygame.display.set_mode(size, flags)
        display_mode = mode
        _applied_display_mode = mode
        config.reset_present_cache()   # bars must repaint on the new surface
        print(f"Display set to: {['Windowed', 'Fullscreen'][mode]}")
        return True
    except Exception as e:
        print(f"Display mode change failed ({e}), falling back to Windowed")
        try:
            pygame.display.set_mode((WIDTH, HEIGHT), pygame.RESIZABLE)
            config.reset_present_cache()
            display_mode = 0
            _applied_display_mode = 0
        except Exception as e2:
            print(f"FATAL: Cannot create display surface: {e2}")
        return False


# ─────────────────────────────────────────────
# MISSION REPORT
# ─────────────────────────────────────────────

def _mission_report_data(success=True):
    end_t = gc.mission_end_time or _now_ms()
    start_t = gc.mission_start_time or end_t
    elapsed_sec = max(0, (end_t - start_t) // 1000)
    accuracy = int((gc.shots_hit / gc.shots_fired) * 100) if gc.shots_fired > 0 else 0
    civilians_helped = 0
    try:
        civilians_helped = sum(1 for n in gc.walk_npcs if n.get("has_given"))
    except Exception:
        civilians_helped = 0
    try:
        rations_used = max(0, 2 - int(gc.player_rations))
    except Exception:
        rations_used = 0
    if getattr(gc, "active_mission", "MISSION1") == "MISSION2":
        intel_found = bool(getattr(gc, "mission2_evidence_uploaded", False))
    else:
        intel_found = bool(getattr(gc, "notebook_collected", False) or getattr(gc, "warehouse_intel_given", False))
    stealth_clean = bool(getattr(gc, "stealth_clean", False))
    score = 0
    if success:
        score += 40
    score += min(25, int(gc.hostiles_killed) * 3)
    score += min(15, accuracy // 5)
    score += civilians_helped * 8
    score += 10 if intel_found else 0
    score += 8 if stealth_clean else 0
    score -= max(0, (elapsed_sec - 900) // 45) * 2
    score = max(0, min(100, score))
    if not success:
        rank = "FAILED"
    elif score >= 92:
        rank = "S"
    elif score >= 82:
        rank = "A"
    elif score >= 68:
        rank = "B"
    elif score >= 52:
        rank = "C"
    else:
        rank = "D"
    return {
        "kills": int(gc.hostiles_killed),
        "shots_fired": int(gc.shots_fired),
        "shots_hit": int(gc.shots_hit),
        "accuracy": accuracy,
        "time_str": f"{elapsed_sec // 60:02d}:{elapsed_sec % 60:02d}",
        "civilians_helped": civilians_helped,
        "rations_used": rations_used,
        "intel_found": intel_found,
        "stealth_clean": stealth_clean,
        "score": score,
        "rank": rank,
    }


# ─────────────────────────────────────────────
# SLOT SELECT
# ─────────────────────────────────────────────

_SLOT_BACK_RECT = pygame.Rect(WIDTH - 56 - 116, 98, 116, 30)

def draw_slot_select_screen():
    """Draw cohesive Cinematic Noir operation-dossier selection over the 3D desk.

    Pans the live 3D KRAPNET safehouse camera smoothly over the physical
    operation folders on the desk (shifting gently per hovered/selected slot),
    and layers three smoked-glass dossier cards with an 8-mission campaign
    progress track. Same click rectangles / save logic as before.
    """
    global _slot_rects, _slot_focus, menu_notice, menu_notice_timer

    data = save_system.load_data()
    mouse = get_scaled_mouse()
    current_idx = data.get("current_slot", 0)
    new = slot_select_purpose == "new"

    # Live 3D safehouse desk view, tracking the focused physical dossier folder
    menu.draw_menu_background(station="slot_select", slot_focus=_slot_focus, dim=116)

    # Soft top & bottom noir framing veils so floating header/footer stay crisp
    top_veil = pygame.Surface((WIDTH, 168), pygame.SRCALPHA)
    for vy in range(168):
        a = int(172 * ((1.0 - vy / 167.0) ** 1.5))
        pygame.draw.line(top_veil, (6, 8, 12, a), (0, vy), (WIDTH, vy))
    screen.blit(top_veil, (0, 0))
    bot_veil = pygame.Surface((WIDTH, 110), pygame.SRCALPHA)
    for vy in range(110):
        a = int(182 * ((vy / 109.0) ** 1.6))
        pygame.draw.line(bot_veil, (5, 7, 10, a), (0, vy), (WIDTH, vy))
    screen.blit(bot_veil, (0, HEIGHT - 110))

    # ── Floating Cinematic Header ──
    title_text = "SELECT OPERATION FILE" if new else "CONTINUE CAMPAIGN"
    sub_text = ("Choose a file for the new deployment. Occupied dossiers will be overwritten."
                if new else "Choose an active operation dossier to resume deployment.")
    hx, hy = 56, 44
    _kit.text(screen, "KRAPNET  //  OPERATION ARCHIVE", hx, hy, 10, _kit.AMBER, "bold")
    tf = _kit.font(46, "display")
    screen.blit(tf.render(title_text, True, (0, 0, 0)), (hx + 2, hy + 18))
    screen.blit(tf.render(title_text, True, (240, 236, 224)), (hx, hy + 16))
    _kit.text(screen, _kit.fit(sub_text, 12, WIDTH - 260), hx, hy + 72, 12, (186, 180, 168))

    # Top-right subtle mode chip
    mode_tag = "NEW DEPLOYMENT" if new else "RESUME RECORD"
    tw = _kit.font(10, "bold").size(mode_tag)[0] + 22
    mchip = pygame.Rect(WIDTH - 56 - tw, hy + 20, tw, 24)
    mcs = pygame.Surface(mchip.size, pygame.SRCALPHA)
    mcs.fill((16, 18, 22, 196))
    screen.blit(mcs, mchip.topleft)
    pygame.draw.rect(screen, _kit.EDGE_HI, mchip, 1)
    pygame.draw.rect(screen, _kit.ORANGE if not new else _kit.AMBER, (mchip.x, mchip.y, 3, mchip.h))
    _kit.text(screen, mode_tag, mchip.centerx + 1, mchip.y + 6, 10, _kit.AMBER, "bold", "center")

    # Clickable BACK button (for touchscreens and mouse users)
    back_hot = _SLOT_BACK_RECT.collidepoint(mouse)
    if back_hot:
        menu.note_hover()
    _kit.button(screen, _SLOT_BACK_RECT, "< BACK", hot=back_hot, primary=False)

    # Crisp hairline divider under header
    pygame.draw.line(screen, (72, 60, 46), (hx, hy + 98), (WIDTH - 56, hy + 98), 1)
    pygame.draw.rect(screen, _kit.ORANGE, (hx, hy + 97, 84, 3))

    # ── Three Smoked-Glass Operation Dossier Cards ──
    _slot_rects = []
    card_w, card_h = 280, 344
    gap = 24
    start_x = WIDTH // 2 - (card_w * 3 + gap * 2) // 2
    y = 186

    for i in range(3):
        x = start_x + i * (card_w + gap)
        # Hit rect covers the -8px hover lift so visual and hitbox match.
        rect = pygame.Rect(x, y - 8, card_w, card_h + 8)
        _slot_rects.append(rect)
        slot = data["slots"][i]
        occupied = bool(slot.get("occupied"))
        selectable = new or occupied
        hovered = rect.collidepoint(mouse) and selectable
        if hovered:
            menu.note_hover()
            if _slot_focus != i:
                _slot_focus = i
                audio.play("menu_hover", volume=0.25)
        active = hovered or (selectable and _slot_focus == i)

        card = pygame.Rect(x, y - (8 if active else 0), card_w, card_h)
        # Soft drop shadow + smoked translucent glass plate
        sh = pygame.Surface(card.size, pygame.SRCALPHA)
        sh.fill((0, 0, 0, 140 if active else 100))
        screen.blit(sh, (card.x + 6, card.y + 8))

        plate = pygame.Surface(card.size, pygame.SRCALPHA)
        plate.fill((12, 14, 18, 224 if active else (196 if selectable else 148)))
        screen.blit(plate, card.topleft)

        # Warm top highlight bar & hairline frame
        border_col = _kit.ORANGE if active else ((84, 70, 52) if selectable else (42, 40, 38))
        pygame.draw.rect(screen, border_col, card, 1)
        accent = _kit.ORANGE if active else (_kit.STEEL if occupied else (66, 62, 56))
        pygame.draw.rect(screen, accent, (card.x, card.y, card.w, 3))
        _kit.ticks(screen, card, color=_kit.AMBER if active else (92, 74, 52), size=9, width=1)

        cx = card.x + 22
        done, eyebrow, headline, route_tag = menu.slot_progress_info(slot)

        # File header + sculpted Oswald slot numeral
        _kit.text(screen, _T("app.file_n", n=i + 1), cx, card.y + 18, 10,
                  _kit.AMBER if active else _kit.STEEL, "bold")
        num_col = _kit.AMBER if active else ((220, 214, 200) if selectable else (84, 80, 74))
        num = _kit.font(54, "display").render("%02d" % (i + 1), True, num_col)
        screen.blit(num, (card.right - 20 - num.get_width(), card.y + 4))
        _kit.text(screen, _T("app.save_slot", n=i + 1), cx, card.y + 36, 15,
                  (244, 238, 224) if active else (_kit.TEXT if selectable else _kit.MUTED), "bold")

        # Status chips (ACTIVE / EMPTY + CURRENT / ROUTE)
        chip_label, chip_col = ("ACTIVE", _kit.GOOD) if occupied else ("EMPTY", _kit.DIM)
        chip = pygame.Rect(cx, card.y + 72, _kit.font(10, "bold").size(chip_label)[0] + 16, 20)
        pygame.draw.rect(screen, (20, 22, 26), chip)
        pygame.draw.rect(screen, chip_col, chip, 1)
        _kit.text(screen, chip_label, chip.centerx, chip.y + 4, 10, chip_col, "bold", "center")

        next_x = chip.right + 8
        if occupied and i == current_idx:
            cur = pygame.Rect(next_x, chip.y, _kit.font(10, "bold").size("CURRENT")[0] + 16, 20)
            pygame.draw.rect(screen, (42, 24, 10), cur)
            pygame.draw.rect(screen, _kit.ORANGE, cur, 1)
            _kit.text(screen, "CURRENT", cur.centerx, cur.y + 4, 10, _kit.AMBER, "bold", "center")
            next_x = cur.right + 8
        if route_tag and next_x + 88 < card.right - 14:
            rc = pygame.Rect(next_x, chip.y, _kit.font(10, "bold").size(route_tag)[0] + 14, 20)
            pygame.draw.rect(screen, (20, 26, 36), rc)
            pygame.draw.rect(screen, _kit.STEEL, rc, 1)
            _kit.text(screen, route_tag, rc.centerx, rc.y + 4, 10, _kit.STEEL, "bold", "center")

        pygame.draw.line(screen, (52, 44, 34), (cx, card.y + 106), (card.right - 22, card.y + 106))

        # 8-mission campaign progress track
        _kit.text(screen, "CAMPAIGN PROGRESS", cx, card.y + 118, 10, _kit.MUTED, "bold")
        _kit.text(screen, f"{done}/8", card.right - 22, card.y + 118, 10,
                  _kit.AMBER if occupied else _kit.MUTED, "bold", "right")
        bar_y = card.y + 136
        seg_w = (card_w - 44 - 7 * 4) // 8
        for m_i in range(8):
            sr = pygame.Rect(cx + m_i * (seg_w + 4), bar_y, seg_w, 6)
            if m_i < done:
                pygame.draw.rect(screen, _kit.AMBER, sr)
            elif occupied and m_i == done:
                pygame.draw.rect(screen, _kit.STEEL, sr)
            else:
                pygame.draw.rect(screen, (34, 34, 38), sr)

        # Mission headline & dossier metadata
        if occupied:
            l1 = eyebrow
            mission = headline
            rows = (("PLAYTIME", slot.get("total_time", "00:00")),
                    ("LAST SAVED", save_system.format_timestamp(slot.get("updated_at"))))
        else:
            l1 = "NEW OPERATION" if new else "NO SAVE DATA"
            mission = "Begins at Route 12 Arrival" if new else "No record in this dossier"
            rows = (("PLAYTIME", "--:--"), ("LAST SAVED", "never"))

        _kit.text(screen, l1, cx, card.y + 158, 10, _kit.AMBER_DIM, "bold")
        _kit.text(screen, _kit.fit(mission, 13, card_w - 44, "semibold"), cx, card.y + 176, 13,
                  _kit.TEXT if occupied else _kit.DIM, "semibold")

        for n, (k, v) in enumerate(rows):
            ry = card.y + 214 + n * 24
            _kit.text(screen, k, cx, ry, 10, _kit.MUTED)
            _kit.text(screen, v, card.right - 22, ry, 11,
                      _kit.DIM if occupied else _kit.MUTED, "bold", "right")

        # Action button strip at bottom of card
        strip = pygame.Rect(card.x + 18, card.bottom - 52, card_w - 36, 36)
        if new:
            action = "OVERWRITE DOSSIER" if occupied else "CREATE DOSSIER"
        else:
            action = "RESUME OPERATION" if occupied else "NO DATA"

        if selectable:
            _kit.button(screen, strip, action, hot=active, primary=False)
            if new and occupied:
                pygame.draw.rect(screen, _kit.BAD, strip, 1)
        else:
            pygame.draw.rect(screen, (16, 17, 20), strip)
            pygame.draw.rect(screen, (44, 42, 40), strip, 1)
            _kit.text(screen, action, strip.centerx, strip.y + 10, 12, _kit.MUTED, "bold", "center")

    # ── Floating Minimal Footer ──
    footer_text = ("Starting a new campaign overwrites any existing record in the chosen file."
                   if new else "Select an occupied operation dossier to continue.")
    _kit.text(screen, _kit.fit(footer_text, 11, 560), 56, HEIGHT - 34, 11,
              (196, 148, 102) if new else (142, 138, 130))
    _kit.key_hints(screen, [("A/D", "SELECT"), ("ENTER", "OPEN"), ("ESC", "BACK")],
                   WIDTH - 56, HEIGHT - 37, color=(136, 132, 124))

    if menu_notice_timer > 0:
        _kit.toast(screen, menu_notice, HEIGHT - 96)
        menu_notice_timer -= 1


# ─────────────────────────────────────────────
# BRIEFING
# ─────────────────────────────────────────────

def start_briefing(kind="warehouse"):
    global briefing_timer, briefing_kind, _last_briefing_title_chars
    briefing_timer = 0
    briefing_kind = kind
    _last_briefing_title_chars = 0
    audio.play("radio_static", volume=0.22)
    audio.play("menu_click", volume=0.35)


def finish_briefing():
    if briefing_kind == "warehouse":
        gc.start_mission(preserve_timer=True)
        start_cutscene(gc.dropoff_shots, "GAME", use_fades=True)
        trigger_transition("CUTSCENE")
        pygame.mouse.set_visible(False)


def draw_briefing_screen():
    global _last_briefing_title_chars
    t = briefing_timer
    for y in range(HEIGHT):
        p = y / HEIGHT
        col = (int(4 + p * 6), int(8 + p * 12), int(15 + p * 22))
        pygame.draw.line(screen, col, (0, y), (WIDTH, y))
    rng = random.Random(t // 2)
    for _ in range(55):
        nx = rng.randint(0, WIDTH - 1)
        ny = rng.randint(0, HEIGHT - 1)
        shade = rng.randint(12, 32)
        screen.set_at((nx, ny), (shade, shade + 4, shade + 10))
    for y in range((t * 2) % 6, HEIGHT, 6):
        pygame.draw.line(screen, (0, 0, 0, 32), (0, y), (WIDTH, y), 1)
    sweep_y = int((t * 2.4) % (HEIGHT + 120)) - 60
    sweep = pygame.Surface((WIDTH, 80), pygame.SRCALPHA)
    for i in range(80):
        a = int(36 * (1 - abs(i - 40) / 40))
        pygame.draw.line(sweep, (45, 110, 160, max(0, a)), (0, i), (WIDTH, i))
    screen.blit(sweep, (0, sweep_y))
    panel_w, panel_h = min(860, WIDTH - 110), 470
    panel_x = WIDTH // 2 - panel_w // 2
    panel_y = HEIGHT // 2 - panel_h // 2 - 4
    panel = pygame.Surface((panel_w, panel_h), pygame.SRCALPHA)
    panel.fill((5, 10, 17, 232))
    pygame.draw.rect(panel, (45, 88, 126, 170), panel.get_rect(), 1)
    pygame.draw.rect(panel, C_KRAP_BLUE, (0, 0, 4, panel_h))
    pygame.draw.line(panel, (45, 88, 126, 120), (18, 64), (panel_w - 18, 64), 1)
    screen.blit(panel, (panel_x, panel_y))
    if 18 < t < 80 or (t // 45) % 5 == 0:
        for _ in range(3):
            gy = panel_y + rng.randint(20, panel_h - 20)
            gh = rng.randint(2, 7)
            gx = panel_x + rng.randint(-16, 16)
            strip = pygame.Surface((panel_w, gh), pygame.SRCALPHA)
            strip.fill((90, 170, 220, rng.randint(18, 45)))
            screen.blit(strip, (gx, gy))

    def blit_alpha(surf, x, y, alpha):
        surf.set_alpha(max(0, min(255, int(alpha))))
        screen.blit(surf, (x, y))

    boot_alpha = min(255, t * 7)
    eyebrow = font_terminal_small.render(_T("app.krap_signal_intercepted"), True, (85, 170, 220))
    blit_alpha(eyebrow, panel_x + 24, panel_y + 20, boot_alpha)
    stamp = font_terminal_small.render(_T("app.field_copy_unverified"), True, (190, 80, 60))
    blit_alpha(stamp, panel_x + panel_w - stamp.get_width() - 22, panel_y + 20, boot_alpha)
    from core import subtitles_i18n as _i18n
    title_text = _i18n.tr_briefing("MISSION BRIEFING")
    title_chars = min(len(title_text), max(0, (t - 28) // 2))
    if title_chars > _last_briefing_title_chars:
        ch = title_text[title_chars - 1]
        _play_typewriter_tick(ch, title_chars - 1, volume=0.095)
        _last_briefing_title_chars = title_chars
    title = pygame.font.SysFont("Consolas", 40, bold=True).render(title_text[:title_chars], True, (220, 225, 220))
    blit_alpha(title, panel_x + 36, panel_y + 86, 255)
    loc_alpha = min(255, max(0, (t - 62) * 6))
    lines = [
        (_i18n.tr_briefing("OPERATION"), _i18n.tr_briefing("BLACK NOTEBOOK")),
        (_i18n.tr_briefing("LOCATION"), _i18n.tr_briefing("KILEMENO HARBOR DISTRICT / WAREHOUSE ROW")),
        (_i18n.tr_briefing("STATUS"), _i18n.tr_briefing("OFFSHORE RIGS DESTROYED - UNKNOWN ATTACK CRAFT CONFIRMED")),
    ]
    value_x = panel_x + 170
    max_value_w = panel_w - 210
    for i, (label, value) in enumerate(lines):
        y = panel_y + 150 + i * 42
        lbl = font_terminal_small.render(label, True, (65, 120, 160))
        val_font = font_terminal
        val = val_font.render(value, True, (190, 190, 176))
        if val.get_width() > max_value_w:
            val_font = font_prompt
            val = val_font.render(value, True, (190, 190, 176))
        blit_alpha(lbl, panel_x + 42, y, loc_alpha - i * 35)
        blit_alpha(val, value_x, y - 4, loc_alpha - i * 35)
    obj_alpha = min(255, max(0, (t - 128) * 5))
    obj_divider_y = panel_y + 292
    pygame.draw.line(screen, (35, 68, 96), (panel_x + 36, obj_divider_y), (panel_x + panel_w - 36, obj_divider_y), 1)
    obj_title = font_terminal.render(_i18n.tr_briefing(_T("app.objectives")), True, (255, 150, 60))
    blit_alpha(obj_title, panel_x + 42, panel_y + 312, obj_alpha)
    objectives = [
        _i18n.tr_briefing("Infiltrate the warehouse perimeter"),
        _i18n.tr_briefing("Locate and recover the black notebook"),
        _i18n.tr_briefing("Escape through the service exit"),
    ]
    for i, txt in enumerate(objectives):
        alpha = obj_alpha - i * 30
        # Drawn square: "■" rendered as text is tofu on the bundled font.
        bullet = pygame.Surface((10, 10), pygame.SRCALPHA)
        bullet.fill((65, 150, 210, 255))
        line = font_prompt.render(txt, True, (205, 205, 195))
        row_y = panel_y + 350 + i * 26
        blit_alpha(bullet, panel_x + 48, row_y + 4, alpha)
        blit_alpha(line, panel_x + 72, row_y, alpha)
    bar_w = int((panel_w - 72) * min(1.0, max(0, (t - 42) / max(1, BRIEFING_DURATION - 92))))
    bar_y = panel_y + panel_h - 34
    pygame.draw.rect(screen, (10, 20, 30), (panel_x + 36, bar_y, panel_w - 72, 5))
    pygame.draw.rect(screen, C_KRAP_BLUE, (panel_x + 36, bar_y, bar_w, 5))
    prompt_txt = _i18n.tr_briefing("PRESS SPACE TO DEPLOY" if t > 115 else "DECODING FIELD TRANSMISSION...")
    prompt_col = C_ORANGE if t > 115 else (95, 125, 145)
    prompt = font_terminal_small.render(prompt_txt, True, prompt_col)
    if t <= 115 or (_now_ms() // 450) % 2 == 0:
        blit_alpha(prompt, WIDTH // 2 - prompt.get_width() // 2, panel_y + panel_h + 22, min(255, t * 5))
    draw_scanlines(screen)
    draw_vignette(screen, strength=155)


# ─────────────────────────────────────────────
# DEV ARGS
# ─────────────────────────────────────────────

def _dev_flag_value(raw, name, default=None):
    """Return the value of `--name VALUE` / `--name=VALUE`, or *default*."""
    for _i, _a in enumerate(raw):
        if _a == name and _i + 1 < len(raw):
            return raw[_i + 1]
        if _a.startswith(name + "="):
            return _a.split("=", 1)[1]
    return default


def _run_settings_jump(jump_name):
    """Jump to a chapter/scene from Settings with disk save-lock enabled.

    Locks ``save_system`` BEFORE invoking ``_apply_dev_args`` so the player's
    real campaign save slot on disk is never modified or overwritten.
    """
    global _settings_return_to
    if jump_flag(jump_name) is None:
        return False
    if not menu.is_jump_unlocked(jump_name, save_system.get_unlocked_missions()):
        return False
    save_system.set_save_locked(True)
    _settings_return_to = "MENU"
    try:
        audio.hard_stop()
    except Exception:
        pass
    try:
        _runtime_perf.trim_mobile_memory(keep_mission=None)
    except Exception:
        pass
    STATE.safe_keypad_active = False
    STATE.active_read_note = None
    _apply_dev_args(["--jump", jump_name])
    return True


def _apply_dev_args(argv=None):
    global _frozen_cx, _frozen_cy, slot_select_purpose
    raw = list(sys.argv[1:]) if argv is None else list(argv)
    args = set(raw)
    if "--list-jumps" in args:
        print("Dev jump targets (python acaristan.py --jump NAME):")
        for _name, (_flag, _desc) in DEV_JUMPS.items():
            print(f"  {_name:<20} {_desc}")
            print(f"  {'':<20} (also: python acaristan.py {_flag})")
        print("\nUsage: python acaristan.py --jump NAME [extra flags...]")
        print("   or: python tools/dev.py NAME")
        sys.exit(0)
    # --jump NAME / --jump=NAME: look up the canonical flag in the
    # core.dev_jumps registry and inject it so the chain below handles it.
    _jump = None
    for _i, _a in enumerate(raw):
        if _a == "--jump" and _i + 1 < len(raw):
            _jump = raw[_i + 1]
            break
        if _a.startswith("--jump="):
            _jump = _a.split("=", 1)[1]
            break
    if _jump is not None:
        _flag = jump_flag(_jump)
        if _flag is None:
            print(f"Unknown --jump target {_jump!r}. Available targets:")
            for _name in DEV_JUMPS:
                print(f"  {_name}")
            if argv is None:
                sys.exit(2)
            return
        args.add(_flag)
    if "--dev-m1" in args or "--m1" in args:
        # Jump into Mission 1 through its opening handoff, like the briefing
        # screen's finish_briefing(): mission live, then the m1.dropoff radio
        # cut (van pulls away, three radio lines), then gameplay.
        # (--dev-safe goes to the safe keypad instead; --dev-m1-game skips
        # the cutscene entirely, which the trailer bot's act1 expects.)
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        gc.start_mission(preserve_timer=True)
        start_cutscene(gc.dropoff_shots, "GAME", use_fades=True)
        trigger_transition("CUTSCENE")
        pygame.mouse.set_visible(False)
    elif "--dev-m1-game" in args or "--m1-game" in args:
        # Mission 1 gameplay from the start, no dropoff cutscene.
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        gc.start_mission(preserve_timer=True)
        gsm.transition("GAME")
        pygame.mouse.set_visible(False)
    elif "--dev-walk-after" in args or "--walk-after" in args:
        # Walking sim harbor right after the rig-strike cutscene (van parked).
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        gc.start_walking_sim()
        gc.skip_walk_attack()
        trigger_transition("WALK")
        pygame.mouse.set_visible(True)
    elif "--dev-walk" in args or "--walk" in args:
        # Jump into the walking sim harbor from the start.
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        gc.start_walking_sim()
        trigger_transition("WALK")
        pygame.mouse.set_visible(True)
    elif "--dev-safe" in args or "--m1-safe" in args or "--safe" in args:
        # Mission 1 safe/keypad debug jump. Opens the safe keypad immediately
        # so Easter eggs / keypad behavior can be tested without clearing the
        # warehouse first.
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        gc.start_mission(preserve_timer=True)
        try:
            from missions import m1 as _m1
            _m1._init_mission_specials()
            if STATE.NOTEBOOK_POS and STATE.player:
                STATE.player.rect.centerx = STATE.NOTEBOOK_POS[0]
                STATE.player.rect.centery = STATE.NOTEBOOK_POS[1] + 54
                max_x = max(0, _m1.MAP_W * TILE_SIZE - WIDTH)
                max_y = max(0, _m1.MAP_H * TILE_SIZE - HEIGHT)
                STATE.camera_x = max(0, min(max_x, STATE.NOTEBOOK_POS[0] - WIDTH // 2))
                STATE.camera_y = max(0, min(max_y, STATE.NOTEBOOK_POS[1] - HEIGHT // 2))
                _frozen_cx, _frozen_cy = STATE.camera_x, STATE.camera_y
            # Remove hostiles for the debug jump; otherwise closing the keypad
            # instantly drops the tester into a live firefight.
            STATE.enemies = []
            STATE.safe_keypad_active = True
            STATE.safe_keypad_code = ""
            STATE.safe_keypad_target = "742"
            STATE.safe_keypad_callback = interactions._on_safe_opened
            STATE.safe_666_active = False
            STATE.safe_666_timer = 0
            STATE.active_read_note = None
        except Exception as _safe_err:
            print(f"--dev-safe setup failed: {_safe_err}")
        gsm.transition("GAME")
        pygame.mouse.set_visible(True)
    elif "--dev-mission2" in args or "--m2" in args:
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        start_cutscene(gc.mission2_intro_shots, "MISSION2", use_fades=False)
        gsm.transition("CUTSCENE")
        pygame.mouse.set_visible(True)
    elif "--dev-mission2-game" in args or "--m2-game" in args:
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        gc.start_mission2(preserve_timer=True)
        gsm.transition("GAME")
        pygame.mouse.set_visible(False)
    elif "--dev-mission2-sniper" in args or "--m2-sniper" in args:
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        gc.start_mission2_sniper(preserve_timer=True)
        gsm.transition("GAME")
        pygame.mouse.set_visible(False)
    elif "--dev-mission2-after-sniper" in args or "--m2-after-sniper" in args:
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        gc.start_mission2_after_sniper(preserve_timer=True)
        gsm.transition("GAME")
        pygame.mouse.set_visible(False)
    elif "--dev-mission2-flank" in args or "--m2-flank" in args:
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        gc.start_mission2_flank(preserve_timer=True)
        gsm.transition("GAME")
        pygame.mouse.set_visible(False)
    elif "--dev-mission2-truck" in args or "--m2-truck" in args:
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        gc.start_mission2_truck(preserve_timer=True)
        gsm.transition("GAME")
        pygame.mouse.set_visible(False)
    elif "--dev-mission2-evidence" in args or "--m2-evidence" in args:
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        gc.start_mission2_evidence_debug(preserve_timer=True)
        gsm.transition("GAME")
        pygame.mouse.set_visible(False)
    elif ("--dev-mission3-vostral-cutscene" in args or "--m3-vostral-cutscene" in args
          or "--m3-vostral" in args):
        # Jump directly to the Vostral acquisition cinematic.
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        try:
            from missions import m3
            m3.start_mission3_archives_checkpoint(preserve_timer=True)
            STATE.enemies = []
            STATE.m3_archives_cleared = True
            STATE.m3_maru_contacted = True
            STATE.m3_vostral_acquired = True
            STATE.request_vostral_pickup_cutscene = False
            if STATE.player:
                vx, vy = m3._vostral_file_pos()
                STATE.player.rect.center = (vx, vy + 88)
            start_cutscene(gc.vostral_pickup_shots, "GAME", use_fades=True)
            gsm.transition("CUTSCENE")
            pygame.mouse.set_visible(True)
        except Exception as _m3_vostral_err:
            print(f"--m3-vostral-cutscene setup failed: {_m3_vostral_err}")
            gc.start_mission3(preserve_timer=True)
            gsm.transition("GAME")
            pygame.mouse.set_visible(False)
    elif ("--dev-mission3-archives-cutscene" in args or "--m3-archives-cutscene" in args
          or "--m3-archive-cutscene" in args):
        # Jump directly to the seamless Comms → Archives transition. Build the
        # real Archives world first because the cutscene renders that live map.
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        try:
            from missions import m3
            m3.start_mission3_archives_checkpoint(preserve_timer=True)
            STATE.mission3_stage = m3.STAGE_ARCHIVES_TRANSITION
            STATE.mission_phase = "m3_archives_transition"
            STATE.m3_archives_transition_prebuilt = True
            STATE.request_archives_transition_cutscene = False
            start_cutscene(gc.archives_transition_shots, "GAME", use_fades=True)
            gsm.transition("CUTSCENE")
            pygame.mouse.set_visible(True)
        except Exception as _m3_arch_cut_err:
            print(f"--m3-archives-cutscene setup failed: {_m3_arch_cut_err}")
            gc.start_mission3(preserve_timer=True)
            gsm.transition("GAME")
            pygame.mouse.set_visible(False)
    elif ("--dev-mission3-archives" in args or "--m3-archives" in args
          or "--m3-part3" in args or "--dev-m3-part3" in args
          or "--m3-phase4" in args):
        # Skip straight to Mission 3 Phase 4 - Archives Wing.
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        try:
            from missions import m3
            m3.start_mission3_archives_checkpoint(preserve_timer=True)
        except Exception as _m3_arch_err:
            print(f"--m3-archives setup failed: {_m3_arch_err}")
            gc.start_mission3(preserve_timer=True)
        gsm.transition("GAME")
        pygame.mouse.set_visible(False)
    elif ("--dev-mission3-kill-order" in args or "--m3-kill-order" in args
          or "--m3-part5" in args or "--dev-m3-part5" in args
          or "--m3-phase5" in args):
        # Skip straight to Mission 3 Phase 5 - Kill Order ground floor
        # (Slice 5). Grants the Vostral flag + K-9 loadout + Volkov ally
        # via the checkpoint loader, then enters the phase for real.
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        try:
            from missions import m3
            m3.start_mission3_kill_order_checkpoint(preserve_timer=True)
        except Exception as _m3_ko_err:
            print(f"--m3-kill-order setup failed: {_m3_ko_err}")
            gc.start_mission3(preserve_timer=True)
        # Dev flag plays the phase-intro cutscene as well (the in-campaign
        # handoff triggers it via STAGE_KO_TRANSITION; checkpoint code paths
        # that need silence clear the flag themselves).
        STATE.request_ko_transition_cutscene = True
        gsm.transition("GAME")
        pygame.mouse.set_visible(False)
    elif ("--dev-mission3-broadcast-transition" in args
          or "--m3-broadcast-transition" in args
          or "--m3-broadcast-cutscene" in args):
        # Jump directly to the Kill Order → Broadcast transition (Slice 5 → 6).
        # Loads the KO world so the exfil staging matches, then plays the
        # transition cutscene; landing continues into the Slice 6 stub.
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        try:
            from missions import m3
            m3.start_mission3_kill_order_checkpoint(preserve_timer=True)
            STATE.mission3_stage = m3.STAGE_BROADCAST_TRANSITION
            STATE.mission_phase = "m3_broadcast_transition"
            STATE.request_broadcast_transition_cutscene = False
            start_cutscene(gc.broadcast_transition_shots, "GAME", use_fades=True)
            gsm.transition("CUTSCENE")
            pygame.mouse.set_visible(True)
        except Exception as _m3_bcast_cut_err:
            print(f"--m3-broadcast-transition setup failed: {_m3_bcast_cut_err}")
            gc.start_mission3(preserve_timer=True)
            gsm.transition("GAME")
            pygame.mouse.set_visible(False)
    elif ("--dev-mission3-broadcast" in args
          or "--m3-broadcast" in args
          or "--m3-slice6" in args):
        # Jump directly to the Broadcast Wing (Slice 6).
        # Grants the Vostral flag and loadout, builds the broadcast world,
        # and starts the combat gauntlet with a fresh 22:00 timer.
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        try:
            from missions import m3
            m3.start_mission3_broadcast_checkpoint()
            gsm.transition("GAME")
            pygame.mouse.set_visible(False)
        except Exception as _m3_bcast_err:
            print(f"--m3-broadcast setup failed: {_m3_bcast_err}")
            gc.start_mission3(preserve_timer=True)
            gsm.transition("GAME")
            pygame.mouse.set_visible(False)
    elif ("--dev-mission3-upload" in args
          or "--m3-upload" in args
          or "--m3-upload-os" in args):
        # Skip the whole slice up to the station PC, with the broadcast OS
        # already booted. For working on the PC session itself.
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        try:
            from missions import m3
            m3.start_mission3_upload_checkpoint()
            gsm.transition("GAME")
            pygame.mouse.set_visible(False)
        except Exception as _m3_up_err:
            print(f"--m3-upload setup failed: {_m3_up_err}")
            gc.start_mission3(preserve_timer=True)
            gsm.transition("GAME")
            pygame.mouse.set_visible(False)
    elif ("--dev-mission3-comms" in args or "--m3-comms" in args
          or "--m3-part2" in args or "--dev-m3-part2" in args):
        # Skip to Mission 3's second playable slice, but still play the
        # service-door -> radio -> comms-wing transition cutscene first.
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        gc.start_mission3(preserve_timer=True)
        # Give the player the expected end-of-cell-block loadout so the Comms
        # Wing starts like a real continuation, not a fresh interrogation state.
        STATE.mission3_stage = "vent_cutscene"
        STATE.mission_phase = "m3_service_transition"
        STATE.mission3_cell_open = True
        STATE.mission3_chair_broken = True
        STATE.mission3_doorway_blocked = False
        STATE.mission3_cell_block_cleared = True
        STATE.mission3_guards_spawned = True
        STATE.player_disarmed = False
        STATE.mission3_weapon = "k9_smg"
        STATE.current_weapon = "k9_smg"
        STATE.k9_unlocked = True
        STATE.k9_mag_size = 24
        STATE.k9_ammo_in_mag = 24
        STATE.k9_spare_mags = 2
        STATE.request_service_transition_cutscene = False
        STATE.request_vent_cutscene = False
        start_cutscene(gc.service_transition_shots, "GAME", use_fades=True)
        trigger_transition("CUTSCENE")
        pygame.mouse.set_visible(True)
    elif ("--dev-mission3-ledger" in args or "--m3-ledger" in args
          or "--dev-m3-ledger" in args):
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        try:
            from missions import m3
            m3.start_black_ledger_debug()
        except Exception as _ledger_err:
            print(f"--m3-ledger setup failed: {_ledger_err}")
            gc.start_mission3(preserve_timer=True)
        gsm.transition("GAME")
        pygame.mouse.set_visible(False)
    elif "--dev-mission3" in args or "--m3" in args:
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        gc.start_mission3(preserve_timer=True)
        start_cutscene(gc.mission3_intro_shots, "GAME", use_fades=True)
        trigger_transition("CUTSCENE")
        pygame.mouse.set_visible(True)
    elif "--dev-audio-parade" in args or "--audio-parade" in args:
        # Audio verification walk: drop into the Comms Wing with verbose sound
        # logging so every triggered sound prints its name. Walk it with
        # headphones and tune volumes by feel.
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        try:
            from missions import m3
            m3.start_mission3_comms_checkpoint(preserve_timer=True)
        except Exception as _parade_err:
            print(f"--dev-audio-parade setup failed: {_parade_err}")
            gc.start_mission3(preserve_timer=True)
        audio.verbose = True
        gsm.transition("GAME")
        pygame.mouse.set_visible(False)
    elif ("--dev-mission3-game" in args or "--m3-game" in args
          or "--dev-m3-game" in args or "--m3-skip" in args):
        # NEW: skip the Mission 3 intro/breach/interrogation cutscenes and
        # drop straight into playable breakout gameplay (post-Volkov-breach,
        # with the chair leg; you still sharpen the shiv at the drain).
        # Mirrors start_mission3_breakout_checkpoint().
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        try:
            from missions import m3
            m3.start_mission3_breakout_checkpoint(preserve_timer=True)
        except Exception as _m3_dev_err:
            print(f"--dev-mission3-game setup failed: {_m3_dev_err}")
            gc.start_mission3(preserve_timer=True)
        gsm.transition("GAME")
        pygame.mouse.set_visible(False)
        pygame.mouse.set_visible(True)
    elif ("--dev-mission4" in args or "--m4" in args
          or "--dev-mission4-intro" in args):
        # Mission 4: play the real intro cutscene (m4aftermath art), then
        # chain into STAGE_AFTERMATH gameplay on cutscene end (after=MISSION4).
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        gc.start_mission4(preserve_timer=True)
        start_cutscene(gc.mission4_intro_shots, "MISSION4", use_fades=True)
        trigger_transition("CUTSCENE")
        pygame.mouse.set_visible(True)
    elif ("--dev-mission4-game" in args or "--m4-game" in args):
        # Skip the intro and drop straight into the curfew-street shell.
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        try:
            from missions import m4
            m4.start_m4(preserve_timer=True)
        except Exception as _m4_dev_err:
            print(f"--dev-mission4-game setup failed: {_m4_dev_err}")
            gc.start_mission4(preserve_timer=True)
        gsm.transition("GAME")
        pygame.mouse.set_visible(False)
    elif ("--dev-mission4-station" in args or "--m4-station" in args):
        # Radio-station interior checkpoint (liaison meet resume point).
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        try:
            gc.start_mission4_station_checkpoint(preserve_timer=True)
        except Exception as _m4_st_err:
            print(f"--dev-mission4-station setup failed: {_m4_st_err}")
            gc.start_mission4(preserve_timer=True)
        gsm.transition("GAME")
        pygame.mouse.set_visible(False)
    elif ("--dev-mission4-tower" in args or "--m4-tower" in args):
        # Transmitter hold (siege checkpoint) - deepest M4 resume point.
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        try:
            gc.start_mission4_tower_checkpoint(preserve_timer=True)
        except Exception as _m4_tw_err:
            print(f"--dev-mission4-tower setup failed: {_m4_tw_err}")
            gc.start_mission4(preserve_timer=True)
        gsm.transition("GAME")
        pygame.mouse.set_visible(False)
    elif "--dev-mission0" in args or "--m0" in args:
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        gc.start_mission0(preserve_timer=True)
        gsm.transition("GAME")
        pygame.mouse.set_visible(False)
    elif ("--dev-mission5" in args or "--m5" in args
          or "--dev-mission5-intro" in args):
        # Mission 5: play the martial-law bulletin chain, then drop into the
        # Guard HQ walk on cutscene end (after=MISSION5).
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        gc.start_mission5(preserve_timer=True)
        start_cutscene(gc.mission5_intro_shots, "MISSION5", use_fades=True)
        trigger_transition("CUTSCENE")
        pygame.mouse.set_visible(True)
    elif ("--dev-mission5-hq" in args or "--m5-hq" in args):
        # Guard HQ walking sim (phase 2) - squadmates, Vasile's office.
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        try:
            gc.start_mission5_hq_checkpoint(preserve_timer=True)
        except Exception as _m5_hq_err:
            print(f"--dev-mission5-hq setup failed: {_m5_hq_err}")
            gc.start_mission5(preserve_timer=True)
        gsm.transition("GAME")
        pygame.mouse.set_visible(False)
    elif ("--dev-mission5-game" in args or "--m5-game" in args):
        # Skip the bulletin + HQ and drop straight onto the curfew avenue.
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        try:
            gc.start_mission5_quarter_checkpoint(preserve_timer=True)
        except Exception as _m5_dev_err:
            print(f"--dev-mission5-game setup failed: {_m5_dev_err}")
            gc.start_mission5(preserve_timer=True)
        gsm.transition("GAME")
        pygame.mouse.set_visible(False)
    elif ("--dev-mission5-printworks" in args or "--m5-printworks" in args):
        # MAG print works interior - find Maru, then the Guard raid.
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        try:
            gc.start_mission5_printworks_checkpoint(preserve_timer=True)
        except Exception as _m5_pw_err:
            print(f"--dev-mission5-printworks setup failed: {_m5_pw_err}")
            gc.start_mission5(preserve_timer=True)
        gsm.transition("GAME")
        pygame.mouse.set_visible(False)
    elif ("--dev-mission5-tunnel" in args or "--m5-tunnel" in args):
        # Basement tunnel escort - deepest M5 resume point.
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        try:
            gc.start_mission5_tunnel_checkpoint(preserve_timer=True)
        except Exception as _m5_tn_err:
            print(f"--dev-mission5-tunnel setup failed: {_m5_tn_err}")
            gc.start_mission5(preserve_timer=True)
        gsm.transition("GAME")
        pygame.mouse.set_visible(False)
    elif ("--dev-mission5-ending" in args or "--m5-ending" in args
          or "--dev-m5-ending" in args):
        # Mission 5 finale - shadow standoff at the river. Builds the tunnel
        # world first (save marker / outfit / Maru state) then plays the
        # ending cutscene straight to MISSION_COMPLETE.
        gc.mission_start_time = _now_ms()
        gc.mission_end_time = 0
        try:
            gc.start_mission5_tunnel_checkpoint(preserve_timer=True)
        except Exception as _m5_end_err:
            print(f"--dev-mission5-ending setup failed: {_m5_end_err}")
            gc.start_mission5(preserve_timer=True)
        start_cutscene(gc.mission5_ending_shots, "MISSION5_COMPLETE", use_fades=True)
        trigger_transition("CUTSCENE")
        pygame.mouse.set_visible(True)
    elif "--dev-mission6" in args or "--m6" in args:
        gc.mission_start_time = _now_ms(); gc.mission_end_time = 0
        gc.start_mission6(preserve_timer=True)
        _start_m6_cutscene(gc.mission6_intro_shots, "MISSION6"); pygame.mouse.set_visible(True)
    elif ("--dev-mission6-game" in args or "--m6-game" in args
          or "--dev-mission6-crossing" in args or "--m6-crossing" in args
          or "--dev-mission6-rail" in args or "--m6-rail" in args):
        # Top-down gameplay, skipping the intro film: customs, crossing or yard.
        gc.mission_start_time = _now_ms(); gc.mission_end_time = 0
        if "--dev-mission6-crossing" in args or "--m6-crossing" in args:
            gc.start_mission6_noman_checkpoint(preserve_timer=True)
        elif "--dev-mission6-rail" in args or "--m6-rail" in args:
            gc.start_mission6_rail_checkpoint(preserve_timer=True)
        else:
            gc.start_mission6_customs_checkpoint(preserve_timer=True)
        gsm.transition("GAME"); pygame.mouse.set_visible(False)
    elif "--dev-mission6-boxcar" in args or "--m6-boxcar" in args:
        # Rail yard, standing at Volkov's boxcar: E starts the 3D conversation.
        gc.start_mission6_rail_checkpoint(preserve_timer=True)
        try:
            from missions.m6 import meta as _m6m  # lazy: M6-only data
            _c, _r = _m6m.STAGE_ANCHORS[_m6m.STAGE_RAIL]
            if STATE.player:
                STATE.player.rect.center = (_c * TILE_SIZE + TILE_SIZE // 2,
                                            _r * TILE_SIZE + TILE_SIZE // 2)
        except Exception:
            pass
        gsm.transition("GAME"); pygame.mouse.set_visible(False)
    elif ("--dev-mission6-train" in args or "--m6-train" in args
              or "--dev-mission6-3d" in args or "--m6-3d" in args
              or "--dev-mission6-shootout" in args or "--m6-shootout" in args):
        gc.start_mission6_train_checkpoint(preserve_timer=True); gsm.transition("GAME"); pygame.mouse.set_visible(False)
    elif "--dev-mission6-yard" in args or "--m6-yard" in args:
        # Straight into the "Who is Ucilev?" fight (train scene skipped).
        gc.start_mission6_train_checkpoint(preserve_timer=True)
        try:
            from missions.m6 import train3d as _m6_train, flow as _m6_flow
            _m6_train.reset()           # no handoff: the ending must not start
            STATE.m6_train_active = False
            _m6_flow._enter_yard()
        except Exception as exc:
            print("dev yard start failed:", exc)
        gsm.transition("GAME"); pygame.mouse.set_visible(False)
    elif "--dev-mission6-ending" in args or "--m6-ending" in args:
        gc.start_mission6_rail_checkpoint(preserve_timer=True)
        _start_m6_cutscene(gc.mission6_ending_shots, "MISSION6_COMPLETE"); pygame.mouse.set_visible(True)
    elif "--dev-mission6-heli" in args or "--m6-heli" in args:
        # Ending film from the helicopter pickup through the title card.
        gc.start_mission6_rail_checkpoint(preserve_timer=True)
        _shots = list(gc.mission6_ending_shots)
        _i = next((i for i, s in enumerate(_shots)
                   if isinstance(s, dict) and s.get("scene") == "m6_helicopter"), 0)
        _start_m6_cutscene(_shots[_i:], "MISSION6_COMPLETE"); pygame.mouse.set_visible(True)
    elif "--dev-mission7" in args or "--m7" in args:
        # Mission 7 from the top: the arrival film, then the chores.
        gc.mission_start_time = _now_ms(); gc.mission_end_time = 0
        gc.start_mission7(preserve_timer=True)
        gsm.transition("GAME"); pygame.mouse.set_visible(False)
    elif "--dev-mission7-arrival" in args:
        # Mission 7 stage jumps (dev_jumps m7-<stage>); tokens match missions.m7.meta.STAGES.
        gc.mission_start_time = _now_ms(); gc.mission_end_time = 0
        gc.start_mission7_stage("arrival")
        gsm.transition("GAME"); pygame.mouse.set_visible(False)
    elif "--dev-mission7-chores" in args:
        gc.mission_start_time = _now_ms(); gc.mission_end_time = 0
        gc.start_mission7_stage("chores")
        gsm.transition("GAME"); pygame.mouse.set_visible(False)
    elif "--dev-mission7-runner" in args:
        gc.mission_start_time = _now_ms(); gc.mission_end_time = 0
        gc.start_mission7_stage("runner")
        gsm.transition("GAME"); pygame.mouse.set_visible(False)
    elif "--dev-mission7-prep" in args:
        gc.mission_start_time = _now_ms(); gc.mission_end_time = 0
        gc.start_mission7_stage("prep")
        gsm.transition("GAME"); pygame.mouse.set_visible(False)
    elif ("--dev-mission7-raid" in args or "--dev-mission7-raid-prepped" in args
          or "--dev-mission7-raid-w2" in args or "--dev-mission7-raid-w3" in args):
        # Raid jumps. The plain one takes --m7-preps=tractor,shed,loft and --m7-cp=1|2.
        _o = dict(a[2:].split("=", 1) for a in raw if a.startswith("--m7-") and "=" in a)
        _preps = [p for p in _o.get("m7-preps", "").split(",") if p]
        _cp = int(_o["m7-cp"]) if _o.get("m7-cp", "").isdigit() else 0
        if "--dev-mission7-raid-prepped" in args:
            _preps = ["tractor", "shed", "loft"]
        elif "--dev-mission7-raid-w2" in args:
            _cp = 1
        elif "--dev-mission7-raid-w3" in args:
            _cp = 2
        gc.mission_start_time = _now_ms(); gc.mission_end_time = 0
        gc.start_mission7_raid(_preps, _cp)
        gsm.transition("GAME"); pygame.mouse.set_visible(False)
    elif "--dev-mission7-finale" in args:
        gc.mission_start_time = _now_ms(); gc.mission_end_time = 0
        gc.start_mission7_stage("finale")
        gsm.transition("GAME"); pygame.mouse.set_visible(False)
    elif "--dev-mission7-choice" in args:
        gc.mission_start_time = _now_ms(); gc.mission_end_time = 0
        gc.start_mission7_stage("choice")
        gsm.transition("GAME"); pygame.mouse.set_visible(False)
    elif ("--dev-mission7-outro" in args or "--dev-mission7-outro-duty" in args
          or "--dev-mission7-outro-revenge" in args):
        _m7_route = None
        if "--dev-mission7-outro-duty" in args:
            _m7_route = "duty"
        elif "--dev-mission7-outro-revenge" in args:
            _m7_route = "revenge"
        else:
            for _a in args:
                if _a.startswith("--m8-route="):
                    _m7_route = _a.split("=", 1)[1].strip().lower()
        gc.mission_start_time = _now_ms(); gc.mission_end_time = 0
        gc.start_mission7_outro(_m7_route)
        gsm.transition("GAME"); pygame.mouse.set_visible(False)
    elif ("--dev-mission8" in args or "--dev-mission8-trap" in args
          or "--dev-mission8-gantry" in args or "--dev-mission8-friends" in args
          or "--dev-mission8-kill" in args or "--dev-mission8-chase" in args
          or "--dev-mission8-heli" in args or "--dev-mission8-ending" in args
          or "--dev-mission8-epilogue" in args or "--dev-mission8-credits" in args
          or "--dev-mission8-duty" in args or "--dev-mission8-mansion" in args
          or "--dev-mission8-hall" in args or "--dev-mission8-study" in args
          or "--dev-mission8-helipad" in args or "--dev-mission8-liftoff" in args
          or "--dev-mission8-flight" in args or "--dev-mission8-flight-road" in args
          or "--dev-mission8-flight-tail" in args or "--dev-mission8-flight-ucilev" in args
          or "--dev-mission8-crash" in args or "--dev-mission8-ridge" in args
          or "--dev-mission8-duty-epilogue" in args):
        gc.mission_start_time = _now_ms(); gc.mission_end_time = 0
        _m8_start_state = "GAME"
        if "--dev-mission8-trap" in args:
            _cp8 = 0
            for _a in args:
                if _a.startswith("--m8-cp="):
                    try:
                        _cp8 = max(0, min(4, int(_a.split("=", 1)[1])))
                    except ValueError:
                        pass
            gc.start_mission8_stage("trap", "revenge")
            STATE.m8_trap_cp = _cp8
            if _cp8:
                from missions.m8.revenge import fight3d as _m8_trap  # lazy: M8-only
                _m8_trap.begin()  # rebuilds the fight at STATE.m8_trap_cp
        elif "--dev-mission8-gantry" in args:
            gc.start_mission8_stage("gantry", "revenge")
        elif "--dev-mission8-friends" in args:
            gc.start_mission8_stage("friends", "revenge")
        elif "--dev-mission8-kill" in args:
            gc.start_mission8_stage("kill", "revenge")
        elif "--dev-mission8-heli" in args:
            # Start the chase directly at the Gunship mini-boss stage (cp=3).
            gc.start_mission8_stage("chase", "revenge")
            STATE.m8_chase_cp = 3
            STATE.m8_chase_heli = True
            from missions.m8.revenge import chase3d as _m8_chase  # lazy: M8-only
            _m8_chase.begin()
        elif "--dev-mission8-ending" in args:
            # Start at the crossing (cp=4) with the last jeep already destroyed; the chase ending plays out.
            gc.start_mission8_stage("chase", "revenge")
            STATE.m8_chase_cp = 4
            STATE.m8_chase_ending = True
            from missions.m8.revenge import chase3d as _m8_chase  # lazy: M8-only
            _m8_chase.begin()
        elif "--dev-mission8-chase" in args:
            _cp8 = 0
            for _a in args:
                if _a.startswith("--m8-cp="):
                    try:
                        _cp8 = max(0, min(4, int(_a.split("=", 1)[1])))
                    except ValueError:
                        pass
            gc.start_mission8_stage("chase", "revenge")
            if _cp8:
                STATE.m8_chase_cp = _cp8
                from missions.m8.revenge import chase3d as _m8_chase  # lazy: M8-only
                _m8_chase.begin()
        elif "--dev-mission8-epilogue" in args:
            gc.start_mission8_stage("epilogue", "revenge")
        elif "--dev-mission8-credits" in args:
            gc.start_mission8_stage("epilogue", "revenge")
            STATE.request_m8_cutscene = None
            gc.mission_end_time = _now_ms()
            _m8_start_state = "CREDITS"
        elif "--dev-mission8-duty" in args:
            gc.start_mission8_stage("d_approach", "duty")
        elif ("--dev-mission8-mansion" in args or "--dev-mission8-hall" in args
              or "--dev-mission8-study" in args or "--dev-mission8-helipad" in args):
            _cp8 = 0
            if "--dev-mission8-hall" in args:
                _cp8 = 1
            elif "--dev-mission8-study" in args:
                _cp8 = 3
            elif "--dev-mission8-helipad" in args:
                _cp8 = 4
            else:
                for _a in args:
                    if _a.startswith("--m8-cp="):
                        try:
                            _cp8 = max(0, min(4, int(_a.split("=", 1)[1])))
                        except ValueError:
                            pass
            gc.start_mission8_stage("mansion", "duty")
            if _cp8:
                STATE.m8_mansion_cp = _cp8
                from missions.m8.duty import mansion3d as _m8_mansion  # lazy: M8-only
                _m8_mansion.begin()
        elif "--dev-mission8-liftoff" in args:
            gc.start_mission8_stage("liftoff", "duty")
        elif ("--dev-mission8-flight" in args or "--dev-mission8-flight-road" in args
              or "--dev-mission8-flight-tail" in args or "--dev-mission8-flight-ucilev" in args):
            _cp8 = 0
            if "--dev-mission8-flight-road" in args:
                _cp8 = 1
            elif "--dev-mission8-flight-tail" in args:
                _cp8 = 3
            elif "--dev-mission8-flight-ucilev" in args:
                _cp8 = 4
            else:
                for _a in args:
                    if _a.startswith("--m8-cp="):
                        try:
                            _cp8 = max(0, min(4, int(_a.split("=", 1)[1])))
                        except ValueError:
                            pass
            gc.start_mission8_stage("flight", "duty")
            if _cp8:
                STATE.m8_flight_cp = _cp8
                from missions.m8.duty import flight3d as _m8_flight  # lazy: M8-only
                _m8_flight.begin()
        elif "--dev-mission8-crash" in args:
            gc.start_mission8_stage("crash", "duty")
        elif "--dev-mission8-ridge" in args:
            gc.start_mission8_stage("ridge", "duty")
        elif "--dev-mission8-duty-epilogue" in args:
            gc.start_mission8_stage("d_epilogue", "duty")
        else:
            gc.start_mission8_stage("meet", "revenge")
        gsm.transition(_m8_start_state); pygame.mouse.set_visible(False)
    elif "--dev-slot-select" in args:
        # Dev/screenshot jump: open the save-slot screen directly (skips
        # BOOT_INTRO). Pass `--continue` as well for the CONTINUE variant -
        # tools/slot_select_shot.py captures both.
        slot_select_purpose = "continue" if "--continue" in args else "new"
        gsm.transition("SLOT_SELECT")
        pygame.mouse.set_visible(True)
    elif "--dev-mp-host" in args or "--dev-mp-join" in args:
        # Multiplayer arena duo (tools/mp_arena_duo.py): boot straight onto
        # the MULTIPLAYER browser with the arena panel raised, already
        # hosting or joining - no menu clicks needed.
        _mp_map = _dev_flag_value(raw, "--mp-map", "yard") or "yard"
        _mp_players = 2
        try:
            _mp_players = max(2, min(8, int(
                _dev_flag_value(raw, "--mp-players", "2") or "2")))
        except (TypeError, ValueError):
            pass
        if _mp_map:
            _match_screen.map_name = _mp_map
        _match_screen.players = _mp_players
        gsm.transition("MULTIPLAYER")
        pygame.mouse.set_visible(True)
        _match_screen.open_panel()
        if "--dev-mp-host" in args:
            _mp_port = 27017
            try:
                _mp_port = int(
                    _dev_flag_value(raw, "--mp-port", "27017") or "27017")
            except (TypeError, ValueError):
                pass
            _match_screen.request_host(_mp_port)
        else:
            _mp_addr = (_dev_flag_value(raw, "--dev-mp-join", "") or "").strip()
            if _mp_addr:
                _match_screen.request_join(_mp_addr)
    # Trailer bot flags (AI 1). Gated, off by default, never affects play.
    # Standalone `if` (not elif) so it composes with any --jump target above.
    if "--trailer-bot" in args:
        # lazy: tools.trailer_bot owns _BOT_* state
        from tools import trailer_bot as _bot
        _bot.set_active(True)
        _act = "act1"
        for _i, _a in enumerate(raw):
            if _a == "--trailer-act" and _i + 1 < len(raw):
                _act = raw[_i + 1]
            if _a.startswith("--trailer-act="):
                _act = _a.split("=", 1)[1]
        _bot.reset(_act)


# ═══════════════════════════════════════════════
# FSM STATE CLASSES - FULLY MIGRATED
# ═══════════════════════════════════════════════

def _center_mouse_in_window():
    """Place the OS cursor at the display window center (maps to canvas 500, 350)."""
    try:
        disp = pygame.display.get_surface()
        if disp is None:
            return
        dw, dh = disp.get_size()
        pygame.mouse.set_pos((dw // 2, dh // 2))
        pygame.mouse.get_rel()
        pygame.event.clear(pygame.MOUSEMOTION)
    except Exception:
        pass


class _BootIntroState(GameState):
    name = "BOOT_INTRO"

    # Clean animated-logo-only studio bumper.
    DURATION = 330      # ~5.5s @ 60fps
    FADE_IN = 42
    HOLD_END = 255
    FADE_OUT = 75

    def enter(self):
        self.timer = 0
        self._skip_requested = False
        pygame.mouse.set_visible(False)
        _center_mouse_in_window()
        try:
            audio.play("terminal_beep", volume=0.20)
        except Exception:
            pass

    def handle_event(self, event, mouse_x, mouse_y, keys):
        if event.type == pygame.KEYDOWN and event.key in (
                pygame.K_SPACE, pygame.K_RETURN, pygame.K_ESCAPE):
            self._skip_requested = True
            return True
        if event.type == pygame.MOUSEBUTTONDOWN:
            self._skip_requested = True
            return True
        return False

    def update(self, dt):
        self.timer += 1
        if self._skip_requested or self.timer >= self.DURATION:
            gsm.transition("ENGINE_INTRO")
            # cursor: the engine bumper keeps it hidden and restores it
            # on the way to MENU (see _EngineIntroState).

    def set_ambience(self):
        _set_ambience(set())

    def _alpha(self):
        if self.timer < self.FADE_IN:
            return int(255 * (self.timer / self.FADE_IN))
        if self.timer > self.HOLD_END:
            return int(255 * max(0.0, 1.0 - ((self.timer - self.HOLD_END) / self.FADE_OUT)))
        return 255

    @staticmethod
    def _smooth(v):
        v = max(0.0, min(1.0, v))
        return v * v * (3.0 - 2.0 * v)

    def _draw_retardovici_r_logo(self, surface, cx, cy, t, alpha):
        """Stylized single-R monogram inspired by the studio mark.

        Important: this is NOT RI. It is one heavy R with a triangular negative
        cut and diagonal lower stroke, matching the user's clarification while
        still being original/procedural.
        """
        build = self._smooth((t - 34) / 74.0)
        a = int(alpha * build)
        if a <= 0:
            return

        gx = gy = 0
        if 62 <= t <= 92 and t % 5 in (0, 1):
            rng = random.Random(4000 + t)
            gx = rng.randint(-5, 5)
            gy = rng.randint(-2, 2)

        logo = pygame.Surface((360, 270), pygame.SRCALPHA)
        dark = (232, 238, 235, a)
        red = (168, 28, 24, int(a * 0.95))

        # Construction grid fades as the R finishes stamping in.
        grid_a = int(a * max(0.0, 1.0 - build) * 0.50)
        if grid_a > 0:
            for x in range(48, 314, 28):
                pygame.draw.line(logo, (130, 150, 156, grid_a), (x, 34), (x, 226), 1)
            for y in range(38, 226, 28):
                pygame.draw.line(logo, (130, 150, 156, grid_a), (42, y), (318, y), 1)

        p1 = self._smooth((t - 34) / 32.0)   # stem
        p2 = self._smooth((t - 54) / 38.0)   # bowl
        p3 = self._smooth((t - 78) / 36.0)   # leg/cut
        p4 = self._smooth((t - 112) / 28.0)  # slash accent/frame

        # Draw main R on a mask so we can punch the triangular cutout.
        mask = pygame.Surface((360, 270), pygame.SRCALPHA)

        # Thick left stem.
        stem_h = int(174 * p1)
        pygame.draw.rect(mask, dark, (72, 42 + (174 - stem_h), 48, stem_h))

        # Upper R bowl: blocky top bar + rounded right shoulder + middle bar.
        pygame.draw.rect(mask, dark, (112, 42, int(128 * p2), 42))
        if p2 > 0:
            pygame.draw.rect(mask, dark, (200, 74, int(52 * p2), 66), border_radius=26)
            pygame.draw.rect(mask, dark, (112, 116, int(112 * p2), 34))
            # Fill interior left of rounded shoulder to make it read as a bowl.
            pygame.draw.rect(mask, dark, (166, 76, int(54 * p2), 58))

        # Diagonal lower leg of the R.
        if p3 > 0:
            leg = pygame.Surface((360, 270), pygame.SRCALPHA)
            pygame.draw.polygon(leg, dark, [(112, 142), (166, 142), (256, 222), (196, 222)])
            mask.blit(leg, (0, 0), area=pygame.Rect(0, 0, int(360 * p3), 270))

        # Negative cut: keep it as a sharp diagonal bite inside the R, not a
        # big centered triangle that reads like a separate "A" symbol.
        if p3 > 0:
            cut = pygame.Surface((360, 270), pygame.SRCALPHA)
            # Narrow internal wedge aligned to the lower R leg.
            pygame.draw.polygon(cut, (0, 0, 0, int(255 * p3)), [
                (148, 210), (178, 150), (196, 166), (174, 210)
            ])
            mask.blit(cut, (0, 0), special_flags=pygame.BLEND_RGBA_SUB)
            # Left diagonal bite, also slimmer and less triangle-like.
            bite = pygame.Surface((360, 270), pygame.SRCALPHA)
            pygame.draw.polygon(bite, (0, 0, 0, int(255 * p3)), [
                (82, 224), (154, 112), (166, 122), (102, 224)
            ])
            mask.blit(bite, (0, 0), special_flags=pygame.BLEND_RGBA_SUB)

        logo.blit(mask, (0, 0))

        # Red diagonal accent, separate from the negative cut.
        if p4 > 0:
            slash = pygame.Surface((360, 270), pygame.SRCALPHA)
            pygame.draw.polygon(slash, red, [(52, 232), (142, 94), (158, 104), (82, 242)])
            slash.set_alpha(int(a * p4))
            logo.blit(slash, (0, 0))

        # Frame brackets.
        frame_p = self._smooth((t - 118) / 34.0)
        if frame_p > 0:
            fa = int(a * frame_p * 0.75)
            l = int(58 * frame_p)
            for sx, sy, dx, dy in [(48, 36, 1, 0), (48, 36, 0, 1), (312, 36, -1, 0), (312, 36, 0, 1),
                                   (48, 232, 1, 0), (48, 232, 0, -1), (312, 232, -1, 0), (312, 232, 0, -1)]:
                pygame.draw.line(logo, (142, 34, 30, fa), (sx, sy), (sx + dx * l, sy + dy * l), 2)

        # Subtle distress scratches.
        rng = random.Random(7701)
        for _ in range(12):
            x = rng.randint(70, 270); y = rng.randint(50, 220)
            pygame.draw.line(logo, (0, 0, 0, int(a * 0.20)), (x, y), (x + rng.randint(10, 30), y + rng.randint(-2, 2)), 2)

        glow = logo.copy()
        glow.fill((160, 20, 16, int(a * 0.18)), special_flags=pygame.BLEND_RGBA_MULT)
        surface.blit(glow, (cx - 180 + gx + 5, cy - 135 + gy + 6), special_flags=pygame.BLEND_ADD)
        shadow = logo.copy()
        shadow.fill((0, 0, 0, int(a * 0.8)), special_flags=pygame.BLEND_RGBA_MULT)
        surface.blit(shadow, (cx - 180 + gx + 4, cy - 135 + gy + 5))
        surface.blit(logo, (cx - 180 + gx, cy - 135 + gy))


    def render(self, surface):
        t = self.timer
        a = self._alpha()

        # Clean dark background with subtle red studio glow.
        surface.fill((2, 3, 5))
        for y in range(0, HEIGHT, 3):
            p = y / HEIGHT
            shade = int(5 + 12 * (1.0 - abs(p - 0.52)))
            pygame.draw.rect(surface, (shade, shade + 1, shade + 3), (0, y, WIDTH, 3))

        glow = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        pulse = 0.5 + 0.5 * math.sin(t * 0.04)
        for r, ga in ((420, 18), (260, 30), (140, 42)):
            pygame.draw.circle(glow, (120, 16, 13, int(ga * (0.8 + pulse * 0.25))),
                               (WIDTH // 2, HEIGHT // 2 - 50), r)
        surface.blit(glow, (0, 0), special_flags=pygame.BLEND_ADD)

        # Minimal scanline/noise texture.
        rng = random.Random(3000 + t // 6)
        for _ in range(22):
            x = rng.randrange(0, WIDTH)
            y = rng.randrange(0, HEIGHT)
            pygame.draw.rect(surface, rng.choice([(10, 12, 16), (18, 7, 7), (4, 5, 8)]),
                             (x, y, rng.randrange(14, 80), 1))
        for y in range(0, HEIGHT, 4):
            pygame.draw.line(surface, (0, 0, 0), (0, y), (WIDTH, y))

        # Tiny boot labels, intentionally understated.
        label_a = int(a * self._smooth((t - 18) / 34.0) * 0.55)
        boot = font_terminal_small.render(_T("app.retardovici_inc_studio_ident"), True, (90, 104, 110))
        boot.set_alpha(label_a)
        surface.blit(boot, (56, 54))
        pygame.draw.line(surface, (70, 26, 24), (52, 48), (220, 48), 1)
        pygame.draw.line(surface, (70, 26, 24), (WIDTH - 220, 48), (WIDTH - 52, 48), 1)

        self._draw_retardovici_r_logo(surface, WIDTH // 2, HEIGHT // 2 - 70, t, a)

        # Wordmark.
        name_p = self._smooth((t - 138) / 50.0)
        name_alpha = int(a * name_p)
        _boot_title = getattr(self, "_cached_title", None)
        if _boot_title is None:
            raw_title = font_title.render(_T("app.retardovici"), True, (232, 238, 235))
            tw, th = int(raw_title.get_width() * 0.78), int(raw_title.get_height() * 0.78)
            if os.environ.get("ACA_FAST_2D", "").strip() == "1":
                _boot_title = pygame.transform.scale(raw_title, (tw, th))
            else:
                _boot_title = pygame.transform.smoothscale(raw_title, (tw, th))
            self._cached_title = _boot_title
            _boot_sh = _boot_title.copy()
            _boot_sh.fill((0, 0, 0, 255), special_flags=pygame.BLEND_RGBA_MULT)
            self._cached_title_sh = _boot_sh
        title = _boot_title
        sh = self._cached_title_sh
        title.set_alpha(name_alpha)
        sh.set_alpha(min(235, name_alpha))
        x = WIDTH // 2 - title.get_width() // 2
        y = HEIGHT // 2 + 92
        surface.blit(sh, (x + 4, y + 4))
        surface.blit(title, (x, y))

        inc = font_terminal.render(_T("app.i_n_c"), True, (206, 214, 210))
        inc.set_alpha(name_alpha)
        ix = WIDTH // 2 - inc.get_width() // 2
        iy = y + 66
        ish = font_terminal.render(_T("app.i_n_c"), True, (0, 0, 0))
        ish.set_alpha(min(220, name_alpha))
        surface.blit(ish, (ix + 3, iy + 3))
        surface.blit(inc, (ix, iy))

        # Presents strip.
        strip_p = self._smooth((t - 190) / 42.0)
        if strip_p > 0:
            strip_w = int(420 * strip_p)
            strip = pygame.Surface((strip_w, 26), pygame.SRCALPHA)
            strip.fill((8, 5, 4, int(132 * strip_p)))
            pygame.draw.rect(strip, (130, 30, 24, int(160 * strip_p)), strip.get_rect(), 1)
            txt = font_terminal_small.render(_T("app.presents"), True, (150, 116, 84))
            txt.set_alpha(int(a * strip_p))
            strip.blit(txt, (strip_w // 2 - txt.get_width() // 2, 7))
            surface.blit(strip, (WIDTH // 2 - strip_w // 2, HEIGHT // 2 + 214))

        # Small reveal glitch only, not persistent clutter.
        if 82 < t < 104 and t % 5 in (0, 1):
            gr = pygame.Surface((WIDTH, 20), pygame.SRCALPHA)
            gr.fill((170, 28, 24, 42))
            surface.blit(gr, (_rng_legacy.randint(-10, 10), HEIGHT // 2 + _rng_legacy.randint(-84, 84)))

        if t > 205 and (_now_ms() // 700) % 2 == 0:
            hint = font_terminal_small.render(_T("app.space_enter_to_skip"), True, (82, 76, 66))
            hint.set_alpha(min(a, 96))
            surface.blit(hint, (WIDTH // 2 - hint.get_width() // 2, HEIGHT - 48))

        if a < 255:
            _fade_surf.set_alpha(255 - a)
            surface.blit(_fade_surf, (0, 0))



class _EngineIntroState(GameState):
    name = "ENGINE_INTRO"

    # Engine bumper (RPE6): a pulse trace sweeps across a dark scope,
    # the wordmark lands as the trace completes. Plays after the studio
    # ident (_BootIntroState), before the menu; skippable like it.
    DURATION = 216      # ~3.6s @ 60fps
    FADE_IN = 26
    HOLD_END = 168
    FADE_OUT = 48

    def enter(self):
        self.timer = 0
        self._skip_requested = False
        self._beat_played = False
        pygame.mouse.set_visible(False)

    def handle_event(self, event, mouse_x, mouse_y, keys):
        if event.type == pygame.KEYDOWN and event.key in (
                pygame.K_SPACE, pygame.K_RETURN, pygame.K_ESCAPE):
            self._skip_requested = True
            return True
        if event.type == pygame.MOUSEBUTTONDOWN:
            self._skip_requested = True
            return True
        return False

    def update(self, dt):
        self.timer += 1
        if self.timer == 62 and not self._beat_played:
            self._beat_played = True
            try:
                audio.play("heartbeat", volume=0.32)
            except Exception:
                pass
        if self._skip_requested or self.timer >= self.DURATION:
            gsm.transition("MENU")
            pygame.mouse.set_visible(True)

    def set_ambience(self):
        _set_ambience(set())

    def _alpha(self):
        if self.timer < self.FADE_IN:
            return int(255 * (self.timer / self.FADE_IN))
        if self.timer > self.HOLD_END:
            return int(255 * max(0.0, 1.0 - ((self.timer - self.HOLD_END) / self.FADE_OUT)))
        return 255

    @staticmethod
    def _smooth(v):
        v = max(0.0, min(1.0, v))
        return v * v * (3.0 - 2.0 * v)

    @staticmethod
    def _wave(u):
        """One ECG beat (u in 0..1): P bump, QRS spike, T bump."""
        def g(c, w, amp):
            d = (u - c) / w
            return amp * math.exp(-d * d)
        return (g(0.16, 0.030, 0.14) + g(0.315, 0.010, -0.12)
                + g(0.35, 0.013, 1.0) + g(0.395, 0.014, -0.24)
                + g(0.55, 0.042, 0.18))

    def render(self, surface):
        t = self.timer
        a = self._alpha()

        surface.fill((3, 4, 6))
        for y in range(0, HEIGHT, 4):
            pygame.draw.line(surface, (0, 0, 0), (0, y), (WIDTH, y))

        cx, cy = WIDTH // 2, HEIGHT // 2 - 46

        # Scope grid + baseline.
        for gx in range(cx - 330, cx + 331, 30):
            pygame.draw.line(surface, (10, 15, 17), (gx, cy - 108), (gx, cy + 108))
        for gy in range(cy - 90, cy + 91, 30):
            pygame.draw.line(surface, (10, 15, 17), (cx - 330, gy), (cx + 330, gy))
        pygame.draw.line(surface, (24, 31, 33), (cx - 330, cy), (cx + 330, cy))

        # Understated corner label, mirrored on the studio ident.
        label_a = int(a * self._smooth((t - 14) / 30.0) * 0.55)
        boot = font_terminal_small.render(_T("app.engine_ident"), True, (104, 110, 96))
        boot.set_alpha(label_a)
        surface.blit(boot, (56, 54))
        pygame.draw.line(surface, (86, 64, 26), (52, 48), (220, 48), 1)
        pygame.draw.line(surface, (86, 64, 26), (WIDTH - 220, 48), (WIDTH - 52, 48), 1)

        # Pulse trace: a pen sweeps the scope, two beats wide, the
        # segment right behind the pen burning brighter.
        sweep = self._smooth((t - 24) / 118.0)
        pen = cx - 340 + 680 * sweep
        pts = []
        x = cx - 340
        while x <= pen:
            u = ((x - (cx - 340)) / 340.0) % 1.0
            pts.append((x, cy - self._wave(u) * 92))
            x += 4
        if len(pts) > 2:
            pygame.draw.lines(surface, (92, 62, 18), False, pts, 7)
            pygame.draw.lines(surface, (238, 186, 84), False, pts, 3)
            hx, hy = pts[-1]
            pygame.draw.circle(surface, (120, 84, 24), (int(hx), int(hy)), 9)
            pygame.draw.circle(surface, (255, 214, 120), (int(hx), int(hy)), 4)

        # Wordmark lands as the sweep completes.
        name_p = self._smooth((t - 118) / 28.0)
        name_alpha = int(a * name_p)
        if name_alpha > 0:
            powered = font_terminal_small.render(_T("app.powered_by"), True, (148, 138, 116))
            powered.set_alpha(int(name_alpha * 0.8))
            surface.blit(powered, (cx - powered.get_width() // 2, cy + 72))

            _eng_title = getattr(self, "_cached_title", None)
            if _eng_title is None:
                raw_title = font_title.render(_T("app.engine_name"), True, (236, 238, 234))
                tw, th = int(raw_title.get_width() * 0.78), int(raw_title.get_height() * 0.78)
                if os.environ.get("ACA_FAST_2D", "").strip() == "1":
                    _eng_title = pygame.transform.scale(raw_title, (tw, th))
                else:
                    _eng_title = pygame.transform.smoothscale(raw_title, (tw, th))
                self._cached_title = _eng_title
                _eng_sh = _eng_title.copy()
                _eng_sh.fill((0, 0, 0, 255), special_flags=pygame.BLEND_RGBA_MULT)
                self._cached_title_sh = _eng_sh
            title = _eng_title
            sh = self._cached_title_sh
            title.set_alpha(name_alpha)
            sh.set_alpha(min(235, name_alpha))
            surface.blit(sh, (cx - title.get_width() // 2 + 4, cy + 100))
            surface.blit(title, (cx - title.get_width() // 2, cy + 96))

            gold = font_terminal.render(_T("app.engine_gold"), True, (238, 186, 84))
            gold.set_alpha(name_alpha)
            surface.blit(gold, (cx - gold.get_width() // 2, cy + 168))

        if t > 150 and (_now_ms() // 700) % 2 == 0:
            hint = font_terminal_small.render(_T("app.space_enter_to_skip"), True, (82, 80, 70))
            hint.set_alpha(min(a, 96))
            surface.blit(hint, (WIDTH // 2 - hint.get_width() // 2, HEIGHT - 48))

        if a < 255:
            _fade_surf.set_alpha(255 - a)
            surface.blit(_fade_surf, (0, 0))


class _MenuState(GameState):
    name = "MENU"
    _boot_centered = False

    def enter(self):
        global menu_notice_timer
        save_system.set_save_locked(False)
        menu_notice_timer = 0
        if not self._boot_centered and gsm.previous_name in ("", "BOOT_INTRO", "ENGINE_INTRO"):
            self._boot_centered = True
            _center_mouse_in_window()
        # back at the main menu: nothing from the mission may keep playing
        # (VO, death screams, sniper-film cues, alarms, loops)
        if gsm.previous_name not in ("", "SLOT_SELECT", "SETTINGS", "SHOP", "MULTIPLAYER", "MENU"):
            audio.hard_stop()
            menu.reset_menu_egg(clear_lamp=False)

    def handle_event(self, event, mouse_x, mouse_y, keys):
        global running, menu_notice, menu_notice_timer
        if event.type == pygame.KEYDOWN:
            _egg_open = bool(
                getattr(getattr(menu, "_egg", None), "_egg", None)
                and getattr(menu._egg._egg, "phone_open", False)
            )
            menu.handle_menu_keydown(event)
            if event.key == pygame.K_ESCAPE and not _egg_open:
                try:
                    from mobile import is_mobile as _is_mob_menu
                    if _is_mob_menu():
                        now = _now_ms()
                        prev = getattr(self, "_mob_back_at", 0)
                        if prev and (now - prev) <= 2500:
                            menu.reset_menu_egg(clear_lamp=False)
                            running = False
                        else:
                            self._mob_back_at = now
                            menu_notice = "PRESS BACK AGAIN TO EXIT"
                            menu_notice_timer = 150
                        return
                except Exception:
                    pass
        if menu.handle_menu_event(event, (mouse_x, mouse_y)):
            return
        menu.slot_panel_clicked(event, (mouse_x, mouse_y))
        if menu.buttons[0].is_clicked(event, (mouse_x, mouse_y)) and save_system.has_any_save():
            global slot_select_purpose
            menu.reset_menu_egg(clear_lamp=False)
            slot_select_purpose = "continue"
            gsm.transition("SLOT_SELECT")
        if menu.buttons[1].is_clicked(event, (mouse_x, mouse_y)):
            menu.reset_menu_egg(clear_lamp=False)
            slot_select_purpose = "new"
            gsm.transition("SLOT_SELECT")
        if menu.buttons[2].is_clicked(event, (mouse_x, mouse_y)):
            global mp_state, mp_selected, mp_kick_msg
            menu.reset_menu_egg(clear_lamp=False)
            mp_state = "browser"
            mp_selected = -1
            mp_kick_msg = ""
            gsm.transition("MULTIPLAYER")
        if menu.buttons[3].is_clicked(event, (mouse_x, mouse_y)):
            global _settings_return_to
            menu.reset_menu_egg(clear_lamp=False)
            _settings_return_to = "MENU"
            gsm.transition("SETTINGS")
        if menu.buttons[4].is_clicked(event, (mouse_x, mouse_y)):
            menu.reset_menu_egg(clear_lamp=False)
            running = False

    def update(self, dt):
        pass

    def set_ambience(self):
        _set_ambience(set())

    def render(self, surface):
        global menu_notice_timer, menu_notice
        menu.draw_menu()
        kb_trigger = menu.consume_keyboard_trigger()
        global slot_select_purpose, mp_state, mp_selected, mp_kick_msg, _settings_return_to, running
        if kb_trigger == 0 and save_system.has_any_save():
            menu.reset_menu_egg(clear_lamp=False)
            slot_select_purpose = "continue"
            gsm.transition("SLOT_SELECT")
        elif kb_trigger == 1:
            menu.reset_menu_egg(clear_lamp=False)
            slot_select_purpose = "new"
            gsm.transition("SLOT_SELECT")
        elif kb_trigger == 2:
            menu.reset_menu_egg(clear_lamp=False)
            mp_state = "browser"
            mp_selected = -1
            mp_kick_msg = ""
            gsm.transition("MULTIPLAYER")
        elif kb_trigger == 3:
            menu.reset_menu_egg(clear_lamp=False)
            _settings_return_to = "MENU"
            gsm.transition("SETTINGS")
        elif kb_trigger == 4:
            menu.reset_menu_egg(clear_lamp=False)
            running = False
        if menu_notice_timer > 0:
            _kit.toast(surface, menu_notice, HEIGHT - 120)
            menu_notice_timer -= 1


class _SlotSelectState(GameState):
    name = "SLOT_SELECT"

    def enter(self):
        global _slot_focus
        save_system.set_save_locked(False)
        _slot_focus = save_system.current_slot_index()

    def _activate_slot(self, i):
        """Shared click/keyboard activation for slot index *i*."""
        global slot_select_purpose, menu_notice, menu_notice_timer
        data = save_system.load_data()
        if slot_select_purpose == "continue" and not data["slots"][i].get("occupied"):
            # Locked empty slot in Continue mode - audible + visible deny.
            audio.play("menu_click", volume=0.25)
            menu_notice = "EMPTY SLOT - NO DATA"
            menu_notice_timer = 120
            return
        save_system.select_slot(i)
        audio.play("menu_click", volume=0.5)
        if slot_select_purpose == "new":
            save_system.start_new_campaign(i)
            gc.mission_start_time = _now_ms()
            gc.mission_end_time = 0
            start_cutscene(gc.cutscene1_shots, "WALK", use_fades=False)
            trigger_transition("CUTSCENE")
        else:
            slot = save_system.get_slot(i)
            last = slot.get("last_completed_mission", "")
            progress = slot.get("progress", "")
            if last == "MISSION_1" and progress == "m2" and slot.get("checkpoint") == "shelter":
                gc.mission_start_time = _now_ms()
                gc.mission_end_time = 0
                gc.start_mission2_checkpoint(preserve_timer=True)
                gsm.transition("GAME")
                pygame.mouse.set_visible(False)
            elif last == "MISSION_1":
                gc.mission_start_time = _now_ms()
                gc.mission_end_time = 0
                start_cutscene(gc.mission2_intro_shots, "MISSION2", use_fades=False)
                trigger_transition("CUTSCENE")
            elif last == "MISSION_2" and progress == "m3" and slot.get("checkpoint"):
                # Mid-M3 save: resume at the deepest checkpoint reached.
                from missions import m3
                gc.mission_start_time = _now_ms()
                gc.mission_end_time = 0
                getattr(m3, "start_mission3_%s_checkpoint" % slot["checkpoint"],
                        gc.start_mission3)(preserve_timer=True)
                gsm.transition("GAME")
                pygame.mouse.set_visible(False)
            elif last == "MISSION_2":
                gc.mission_start_time = _now_ms()
                gc.mission_end_time = 0
                gc.start_mission3(preserve_timer=True)
                gsm.transition("GAME")
                pygame.mouse.set_visible(False)
            elif last == "MISSION_8":
                menu_notice = "FULL CAMPAIGN COMPLETE - START A NEW CAMPAIGN"
                menu_notice_timer = 200; gsm.transition("MENU")
            elif progress == "m8":
                # Above MISSION_7 (a mid-M8 save also has last == "MISSION_7").
                gc.mission_start_time = _now_ms(); gc.mission_end_time = 0
                m8_stage = slot.get("checkpoint", "")
                if m8_stage:
                    gc.start_mission8_stage(m8_stage)
                else:
                    gc.start_mission8(preserve_timer=True)
                gsm.transition("GAME"); pygame.mouse.set_visible(False)
            elif last == "MISSION_7":
                # M7 done -> Mission 8 on the route the M7 radio choice saved.
                gc.mission_start_time = _now_ms(); gc.mission_end_time = 0
                gc.start_mission8(preserve_timer=True)
                gsm.transition("GAME"); pygame.mouse.set_visible(False)
            elif progress == "m7":
                # Above the MISSION_6 branch (a mid-M7 save also has
                # last == "MISSION_6") and below MISSION_7 (progress is not
                # cleared on completion).
                gc.mission_start_time = _now_ms(); gc.mission_end_time = 0
                m7_stage = slot.get("checkpoint", "")
                if m7_stage:
                    gc.start_mission7_stage(m7_stage)
                else:
                    gc.start_mission7(preserve_timer=True)
                gsm.transition("GAME"); pygame.mouse.set_visible(False)
            elif last == "MISSION_6":
                # M6 done -> Mission 7 is the next chapter. No M7 intro film
                # yet, so drop straight into its gameplay.
                gc.mission_start_time = _now_ms(); gc.mission_end_time = 0
                gc.start_mission7(preserve_timer=True)
                gsm.transition("GAME"); pygame.mouse.set_visible(False)
            elif progress == "m6":
                gc.mission_start_time = _now_ms(); gc.mission_end_time = 0
                resume_names = {
                    "customs": "start_mission6_customs_checkpoint",
                    "noman": "start_mission6_noman_checkpoint",
                    "rail": "start_mission6_rail_checkpoint",
                    "train": "start_mission6_train_checkpoint",
                    # Old saves from the removed terminal/call stages resume at
                    # the train, the last playable stage.
                    "file": "start_mission6_train_checkpoint",
                    "call": "start_mission6_train_checkpoint",
                }
                resume_name = resume_names.get(slot.get("checkpoint", ""), "start_mission6")
                getattr(gc, resume_name)(preserve_timer=True)
                gsm.transition("GAME"); pygame.mouse.set_visible(False)
            elif last == "MISSION_5":
                gc.mission_start_time = _now_ms(); gc.mission_end_time = 0
                gc.start_mission6(preserve_timer=True)
                _start_m6_cutscene(gc.mission6_intro_shots, "MISSION6")
            elif progress == "m5":
                # Mid-M5 save (below MISSION_5, above MISSION_4).
                gc.mission_start_time = _now_ms()
                gc.mission_end_time = 0
                cp5 = slot.get("checkpoint", "")
                if cp5 == "tunnel" or getattr(STATE, "mission5_tunnel_checkpoint_reached", False):
                    gc.start_mission5_tunnel_checkpoint(preserve_timer=True)
                elif cp5 == "printworks" or getattr(STATE, "mission5_printworks_checkpoint_reached", False):
                    gc.start_mission5_printworks_checkpoint(preserve_timer=True)
                elif cp5 == "quarter" or getattr(STATE, "mission5_quarter_checkpoint_reached", False):
                    gc.start_mission5_quarter_checkpoint(preserve_timer=True)
                else:
                    gc.start_mission5(preserve_timer=True)
                gsm.transition("GAME")
                pygame.mouse.set_visible(False)
            elif last == "MISSION_4":
                # M4 done → Mission 5 is the next chapter. Play the bulletin chain;
                # its after_state="MISSION5" path drops into the Lower Quarter.
                gc.mission_start_time = _now_ms()
                gc.mission_end_time = 0
                gc.start_mission5(preserve_timer=True)
                start_cutscene(gc.mission5_intro_shots, "MISSION5", use_fades=True)
                trigger_transition("CUTSCENE")
            elif progress == "m4":
                # Mid-M4 save (below MISSION_4, above MISSION_3).
                gc.mission_start_time = _now_ms()
                gc.mission_end_time = 0
                cp4 = slot.get("checkpoint", "")
                if cp4 == "tower" or getattr(STATE, "mission4_tower_checkpoint_reached", False):
                    gc.start_mission4_tower_checkpoint(preserve_timer=True)
                elif cp4 == "station" or getattr(STATE, "mission4_station_checkpoint_reached", False):
                    gc.start_mission4_station_checkpoint(preserve_timer=True)
                else:
                    gc.start_mission4(preserve_timer=True)
                gsm.transition("GAME")
                pygame.mouse.set_visible(False)
            elif last == "MISSION_3":
                # M3 done → Mission 4 is the next chapter.
                gc.mission_start_time = _now_ms()
                gc.mission_end_time = 0
                gc.start_mission4(preserve_timer=True)
                gsm.transition("GAME")
                pygame.mouse.set_visible(False)
            elif progress == "m1":
                # Resume Mission 1 gameplay where the player left off.
                gc.start_mission()
                trigger_transition("GAME")
                pygame.mouse.set_visible(False)
            else:
                # In-progress / unknown → resume at the walking sim
                # (skip the opening cutscene the player already saw).
                gc.mission_start_time = _now_ms()
                gc.mission_end_time = 0
                gc.start_walking_sim()
                trigger_transition("WALK")
                pygame.mouse.set_visible(True)

    def handle_event(self, event, mouse_x, mouse_y, keys):
        global _slot_focus
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                gsm.transition("MENU")
                return
            # Keyboard navigation: arrows/WASD move, 1-3 direct, Enter/Space confirm.
            if event.key in (pygame.K_LEFT, pygame.K_a):
                _slot_focus = (_slot_focus - 1) % 3
                audio.play("menu_hover", volume=0.25)
                return
            if event.key in (pygame.K_RIGHT, pygame.K_d):
                _slot_focus = (_slot_focus + 1) % 3
                audio.play("menu_hover", volume=0.25)
                return
            direct = {pygame.K_1: 0, pygame.K_2: 1, pygame.K_3: 2,
                      pygame.K_KP1: 0, pygame.K_KP2: 1, pygame.K_KP3: 2}
            if event.key in direct:
                _slot_focus = direct[event.key]
                audio.play("menu_hover", volume=0.25)
                return
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self._activate_slot(_slot_focus)
                return
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if _SLOT_BACK_RECT.collidepoint(mouse_x, mouse_y):
                audio.play("menu_click", volume=0.4)
                gsm.transition("MENU")
                return
            for i, rect in enumerate(_slot_rects):
                if rect.collidepoint(mouse_x, mouse_y):
                    self._activate_slot(i)
                    break

    def update(self, dt):
        pass

    def set_ambience(self):
        _set_ambience(set())

    def render(self, surface):
        draw_slot_select_screen()


class _MultiplayerState(GameState):
    name = "MULTIPLAYER"

    def handle_event(self, event, mouse_x, mouse_y, keys):
        global mp_state, mp_selected, mp_kick_msg, mp_timer, _shop_return_to
        # While the match screen is up it consumes input first. During a
        # live match it deliberately does NOT consume: gameplay keys must
        # fall through to the match's own per-frame input, which reads the
        # key state rather than events.
        if _match_screen.mode in ("panel", "hosting", "playing", "reconnecting"):
            _match_screen.handle_event(event, (mouse_x, mouse_y))
            if _match_screen.mode == "closed":
                mp_state = "browser"
                mp_selected = -1
                menu_mp.lan_scanner_resume_and_probe()
            return
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 \
                and menu.enter_arena_hit(get_scaled_mouse()):
            _match_screen.open_panel()
            mp_state = "browser"
            return
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            if mp_state == "kicked":
                mp_state = "browser"
                mp_kick_msg = ""
                mp_selected = -1
            elif menu._dm_open_user is not None:
                menu.close_dm()
            else:
                gsm.transition("MENU")
        # Address box first: when it has focus it owns every key, so a typed
        # address can never leak into the chat composer or the DM input.
        if event.type == pygame.KEYDOWN:
            if menu.direct_connect_key(event):
                return
        # Global chat composer: claim the key first when a live relay is up,
        # so typed characters never leak into the DM input below.
        if event.type == pygame.KEYDOWN:
            if menu.relay_chat_key(event):
                return
        if event.type == pygame.MOUSEWHEEL and mp_state == "browser":
            if menu._mp_tab == "SERVERS":
                menu.scroll_server_list(-event.y)
            elif menu._mp_tab == "CONNECTIONS":
                menu.scroll_dm_list(-event.y)
        # Mobile vertical touch-drag scrolling for server & contact lists.
        if mp_state == "browser":
            try:
                from mobile import is_mobile as _is_mob_mp_scr
                if _is_mob_mp_scr():
                    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and 170 <= mouse_y <= HEIGHT - 50:
                        self._mob_scroll_y = mouse_y
                    elif event.type == pygame.MOUSEMOTION and getattr(event, "buttons", (0, 0, 0))[0]:
                        sy = getattr(self, "_mob_scroll_y", None)
                        if sy is not None and abs(mouse_y - sy) >= 34:
                            step = -1 if mouse_y > sy else 1
                            if menu._mp_tab == "SERVERS":
                                menu.scroll_server_list(step)
                            elif menu._mp_tab == "CONNECTIONS":
                                menu.scroll_dm_list(step)
                            self._mob_scroll_y = mouse_y
                    elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                        self._mob_scroll_y = None
            except Exception:
                pass
        if mp_state == "browser":
            if menu._mp_tab == "CONNECTIONS" and menu._dm_open_user is not None:
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_RETURN:
                        menu.send_dm_message()
                    elif event.key == pygame.K_BACKSPACE:
                        menu_mp._dm_input = menu_mp._dm_input[:-1]
                    elif event.key == pygame.K_v and (
                            event.mod & (pygame.KMOD_CTRL | pygame.KMOD_META)):
                        paste = menu.clipboard_text(200 - len(menu_mp._dm_input))
                        if paste:
                            menu_mp._dm_input += paste
                    elif event.unicode and event.unicode.isprintable() and len(menu_mp._dm_input) < 200:
                        menu_mp._dm_input += event.unicode
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                menu.server_back_btn.is_hovered = False
                if menu.server_back_btn.rect.collidepoint(get_scaled_mouse()):
                    gsm.transition("MENU")
                elif menu.connect_bar_click(get_scaled_mouse()):
                    pass
                elif menu.servers_tab_rect.collidepoint(get_scaled_mouse()):
                    menu.switch_mp_tab("SERVERS")
                elif menu.connections_tab_rect.collidepoint(get_scaled_mouse()):
                    menu.switch_mp_tab("CONNECTIONS")
                elif menu.outfitter_btn_rect.collidepoint(get_scaled_mouse()):
                    # Back returns here rather than to the main menu, so a
                    # player who just checked their balance is not made to walk
                    # the whole way back to a match.
                    _shop_return_to = "MULTIPLAYER"
                    _shop_screen.open_panel("MULTIPLAYER")
                    gsm.transition("SHOP")
                elif menu._mp_tab == "SERVERS":
                    if menu.refresh_btn_rect.collidepoint(get_scaled_mouse()):
                        menu.trigger_server_refresh()
                    else:
                        mp_scaled = get_scaled_mouse()
                        for i, _lines, row_h, ry in menu.server_row_layouts():
                            row_rect = pygame.Rect(
                                menu.SERVER_ROW_X,
                                ry,
                                menu.SERVER_ROW_W,
                                row_h - 4,
                            )
                            if row_rect.collidepoint(mp_scaled):
                                join_addr = menu_mp.selected_server_join_addr(i)
                                if join_addr:
                                    _match_screen.open_join_direct(join_addr)
                                    mp_state = "browser"
                                    mp_selected = -1
                                else:
                                    mp_selected = i
                                    menu_mp._connect_msg = "Use HOST / JOIN OPERATION to connect by room code"
                                    menu_mp._connect_msg_age = 0
                                break
                elif menu._mp_tab == "CONNECTIONS":
                    list_x = menu.CONTACTS_X
                    list_y = menu.CONTACTS_Y
                    list_w = menu.CONTACTS_W
                    row_h = menu.CONNECTIONS_ROW_H
                    visible_friends = (menu.SERVER_LIST_LIMIT - list_y) // row_h
                    visible_friends = min(visible_friends, len(menu.CONNECTIONS))
                    mp_scaled = get_scaled_mouse()
                    for vi in range(visible_friends):
                        i = vi + menu._dm_scroll_offset
                        if i >= len(menu.CONNECTIONS):
                            break
                        ry = list_y + vi * row_h
                        row_rect = pygame.Rect(list_x, ry, list_w, row_h - 4)
                        if row_rect.collidepoint(mp_scaled):
                            menu.open_dm(i)
                            break
        elif mp_state == "kicked":
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if menu.kick_dismiss_btn_rect.collidepoint(get_scaled_mouse()):
                    mp_state = "browser"
                    mp_kick_msg = ""
                    mp_selected = -1

    def enter(self):
        # Bring up the relay as soon as the browser is shown. relay_start()
        # only spawns a daemon thread, so this cannot stall the frame.
        try:
            menu.relay_start()
        except Exception as exc:
            print("Multiplayer relay failed to start (non-fatal):", exc)

    def exit(self):
        # Close the socket when leaving the screen. The worker is a daemon,
        # but a clean stop avoids a lingering thread and a half-open port.
        try:
            pygame.event.set_grab(False)
        except Exception:
            pass
        try:
            from mobile.platform import set_text_input as _set_ti
            _set_ti(False)
        except Exception:
            pass
        try:
            menu.relay_stop()
        except Exception:
            pass
        try:
            menu_mp.lan_scanner_stop()
        except Exception:
            pass

    def update(self, dt):
        global mp_state, mp_timer, mp_selected, mp_kick_msg
        # A live match owns the frame. The server browser underneath must
        # not animate or process its own state while players are shooting,
        # or leaving a match would reveal a browser that has drifted.
        try:
            from mobile.platform import set_text_input as _set_ti
            _want_kb = False
            if _match_screen.mode == "panel":
                _want_kb = bool(getattr(_match_screen, "selected_field", "") in ("name", "address", "playit"))
            elif _match_screen.mode in ("hosting", "playing"):
                _want_kb = bool(getattr(_match_screen, "_composing", False))
            elif mp_state == "browser":
                _want_kb = bool(
                    getattr(menu_mp, "_connect_focused", False)
                    or getattr(menu_mp, "_relay_chat_focused", False)
                    or (menu._mp_tab == "CONNECTIONS" and menu._dm_open_user is not None)
                )
            _set_ti(_want_kb)
        except Exception:
            pass
        if _match_screen.mode in ("hosting", "playing", "panel", "reconnecting"):
            _match_screen.update(
                keys,
                (get_scaled_mouse()[0], get_scaled_mouse()[1],
                 get_mouse_pressed()[0]),
                dt)
            if _match_screen.mode == "closed":
                mp_state = "browser"
                menu_mp.lan_scanner_resume_and_probe()
            return
        menu.update_server_browser_animation()
        menu.update_dm_state()
        menu.direct_connect_tick()
        if mp_state == "connecting":
            mp_timer -= 1
            if mp_timer <= 0:
                mp_state = "kicked"
                if 0 <= mp_selected < len(menu.server_list):
                    server_name = menu.server_list[mp_selected][0]
                    mp_kick_msg = menu.get_kick_message_for_server(server_name)
                else:
                    mp_kick_msg = _rng_legacy.choice(menu.KICK_MESSAGES)
                mp_timer = 0

    def set_ambience(self):
        _set_ambience(set())

    def render(self, surface):
        # The match screen paints the whole frame on its own -- it is not an
        # overlay on the browser -- so the browser is skipped entirely.
        if _match_screen.mode in ("hosting", "playing", "panel", "reconnecting"):
            _match_screen.draw(surface)
            return
        menu.draw_menu_background(station="multiplayer", dim=68)
        mp_connect_progress = 0.0
        if mp_state == "connecting":
            mp_connect_progress = 1.0 - max(0, min(180, mp_timer)) / 180.0
        menu.draw_server_browser(
            mp_selected,
            mp_state == "connecting",
            mp_kick_msg if mp_state == "kicked" else "",
            mp_connect_progress,
        )


class _SettingsState(GameState):
    name = "SETTINGS"

    def enter(self):
        global _settings_drag_bar, _binding_capture
        _settings_drag_bar = None
        _binding_capture = None
        _preview_settings()

    def exit(self):
        global _settings_drag_bar, _binding_capture
        _settings_drag_bar = None
        _binding_capture = None

    def handle_event(self, event, mouse_x, mouse_y, keys):
        global _settings_return_to
        if (event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE
                and _binding_capture is None):
            if not getattr(event, "repeat", False):
                _persist_settings()
                target = _settings_return_to
                _settings_return_to = "MENU"
                gsm.transition(target)
            return
        result = handle_settings_event(event)
        if result == "back":
            target = _settings_return_to
            _settings_return_to = "MENU"
            gsm.transition(target)

    def update(self, dt):
        pass

    def set_ambience(self):
        _set_ambience(set())

    def render(self, surface):
        if _settings_return_to == "PAUSED":
            # Shake-free follow camera: frozen overlays must never sit on a
            # mid-kick frame (the live render camera in _frozen_* includes
            # transient shake/kick that would never decay while paused).
            if _PausedState._return_to == "CUTSCENE":
                if active_cutscene is not None and active_cutscene.current_shot is not None:
                    gc.draw_cutscene_scene(surface, active_cutscene.current_shot, active_cutscene.elapsed_ms)
                else:
                    surface.fill((6, 7, 9))
            elif _PausedState._return_to == "WALK":
                gc.draw_walking_sim()
            else:
                gc.game_draw(STATE.camera_x, STATE.camera_y)
            _g = _advance_grain()
            if _g is not None:
                surface.blit(_g, (0, 0))
            surface.blit(_pause_dim_overlay, (0, 0))
        else:
            menu.draw_menu_background(station="settings", dim=176)
        menu.draw_settings(
            settings_active_tab,
            display_mode, res_idx,
            master_volume, music_volume, sfx_volume, mute_on_focus_loss,
            crosshair, crosshair_size, auto_reload, aim_assist, subtitles,
            brightness, scanlines_enabled, grain_enabled, particle_density,
            mouse_sensitivity, invert_mouse,
            STATE.reduced_motion, colorblind_mode,
            shake_scale, flash_reduction, text_speed,
            dynamic_music=dynamic_music, quality_3d=quality_3d,
            gfx_volumetrics=gfx_volumetrics, gfx_ssr=gfx_ssr, gfx_aa=gfx_aa,
            gfx_shadows=gfx_shadows, gfx_camera_fx=gfx_camera_fx,
            voice_volume=voice_volume,
            mobile_fill_mode=mobile_fill_mode, mobile_perf_hud=mobile_perf_hud,
            mobile_quality=mobile_quality, mobile_res_scale=mobile_res_scale,
            mobile_fps_cap=mobile_fps_cap, mobile_perf_mode=mobile_perf_mode,
            save_status=_settings_status, save_failed=_settings_save_failed,
            bindings=_input_adapter.display_bindings(), binding_capture=_binding_capture,
            jump_group=settings_jump_group, save_locked=save_system.is_save_locked(),
            unlocked_missions=save_system.get_unlocked_missions(),
            subtitle_lang=subtitle_lang, frame_rate_screen=frame_rate_screen,
        )


class _ShopState(GameState):
    """The Outfitter: buy and wear cosmetics with Acaribucks.

    Delegates the whole panel to the one ShopScreen instance and keeps only the
    transition here, because a screen that spends money should not also be the
    thing deciding where the player goes next.
    """
    name = "SHOP"

    def enter(self):
        # Whoever navigates here calls open_panel() so the tab and the selected
        # item survive a trip to the match screen and back. This covers the
        # paths that do not - a dev --state=SHOP, or a transition added later -
        # without which the screen renders an empty panel.
        if _shop_screen.mode != "open":
            _shop_screen.open_panel(_shop_return_to)

    def handle_event(self, event, mouse_x, mouse_y, keys):
        global _shop_return_to
        if _shop_screen.handle_event(event, (mouse_x, mouse_y)) == "back":
            target = _shop_return_to
            _shop_return_to = "MENU"
            _shop_screen.close()
            gsm.transition(target)

    def update(self, dt):
        _shop_screen.update(dt)

    def set_ambience(self):
        _set_ambience(set())

    def render(self, surface):
        menu.draw_menu_background(station="multiplayer", dim=176)
        _shop_screen.draw(surface)


class _CutsceneState(GameState):
    name = "CUTSCENE"

    def enter(self):
        if getattr(gsm, "previous_name", "") == "PAUSED":
            return
        self._keep_music_for_credits = False
        cp = active_cutscene
        if cp and cp.current_shot and (cp.current_shot.get("cinematic_controls")
                                       or cp.current_shot.get("hard_cut_in")):
            # The gameplay transition must not consume the opening camera beat.
            cp.start_time = _now_ms()

    def exit(self):
        if getattr(self, "_pausing", False):
            self._pausing = False
            return
        cp = active_cutscene
        if cp and cp.finale_audio:
            cp.finale_audio.stop()
        if (not getattr(self, "_keep_music_for_credits", False)
                and (cp is None or cp.after_state not in ("M1_RESUME", "M7_RESUME", "M8_RESUME"))):
            audio.fade_out_music(900)
        # Dedicated finale cues must not leak into the completion/menu state.
        for name in ("m4_tension", "m4_cuff_close", "m4_crowd", "m4_aftermath",
                     "m4_breath", "m4_roof_air"):
            audio.stop(name)
        _set_ambience(set())

    def _handle_end(self):
        """Called when the last shot finishes. Routes to after_state."""
        global mission_complete_timer, mission_complete_fade
        cp = active_cutscene
        if cp.current_shot and cp.current_shot.get("cinematic_controls"):
            if cp.completed:
                return
            cp.completed = True
            if cp.finale_audio:
                cp.finale_audio.stop()
            voice.stop()
        after = cp.after_state
        if after == "WALK":
            gc.start_walking_sim()
            trigger_transition("WALK")
        elif after == "GAME":
            if getattr(gc, "active_mission", "MISSION1") == "MISSION2":
                gc.grant_seby_os12()
                gc.player_locked = False
                trigger_transition("GAME")
            elif getattr(gc, "active_mission", "MISSION1") == "MISSION3":
                trigger_transition("GAME")
            else:
                gc.start_mission(preserve_timer=True)
                trigger_transition("GAME")
        elif after == "MISSION2":
            gc.start_mission2(preserve_timer=True)
            trigger_transition("GAME")
        elif after == "MISSION2_COMPLETE":
            gsm.transition("MISSION_COMPLETE")
            mission_complete_timer = 0
            mission_complete_fade = 0
            pygame.mouse.set_visible(True)
        elif after == "MISSION_COMPLETE":
            # M1 escape cut (m1.escape) over: the results card, whose SPACE
            # handler starts the M2 intro - the same hand-off the old
            # ESCAPE_CUTSCENE state did.
            gc.mission_end_time = _now_ms()
            gsm.transition("MISSION_COMPLETE")
            mission_complete_timer = 0
            mission_complete_fade = 0
            pygame.mouse.set_visible(True)
        elif after == "MISSION3_COMPLETE":
            gsm.transition("MISSION_COMPLETE")
            mission_complete_timer = 0
            mission_complete_fade = 0
            pygame.mouse.set_visible(True)
        elif after == "MISSION4":
            # M4 intro cutscene over: make sure the mission is live (slot-
            # resume/dev paths may already have started it; re-running is the
            # idempotent start idiom, same as the MISSION2 branch below).
            gc.start_mission4(preserve_timer=True)
            trigger_transition("GAME")
            pygame.mouse.set_visible(False)
        elif after == "MISSION4_COMPLETE":
            gsm.transition("MISSION_COMPLETE")
            mission_complete_timer = 0
            mission_complete_fade = 0
            pygame.mouse.set_visible(True)
        elif after == "MISSION5":
            # M5 bulletin chain over: make sure the mission is live (slot-
            # resume/dev paths may already have started it; re-running is the
            # idempotent start idiom, same as the MISSION4 branch above).
            gc.start_mission5(preserve_timer=True)
            trigger_transition("GAME")
            pygame.mouse.set_visible(False)
        elif after == "M1_RESUME":
            # The George film over live M1 play: straight back in, never a restart.
            audio.stop("elec_hum")       # a skip must not leave the clock humming
            gsm.transition("GAME")
            pygame.mouse.set_visible(False)
        elif after == "M6_RESUME":
            from missions.m6 import flow as _m6_flow  # lazy: M6-only
            _m6_flow.on_m6_cutscene_done(_M6_MID["key"])
            if cp.shots and cp.shots[-1].get("cut_to_play"):
                gsm.transition("GAME")
            else:
                trigger_transition("GAME")
            pygame.mouse.set_visible(False)
        elif after == "M5_RESUME":
            from missions.m5 import flow as _m5_flow  # lazy: M5-only
            _m5_flow.on_m5_cutscene_done(_M5_MID["key"])
            trigger_transition("GAME")
            pygame.mouse.set_visible(False)
        elif after == "MISSION5_COMPLETE":
            gsm.transition("MISSION_COMPLETE")
            mission_complete_timer = 0
            mission_complete_fade = 0
            pygame.mouse.set_visible(True)
        elif after == "MISSION6":
            gc.start_mission6(preserve_timer=True); trigger_transition("GAME"); pygame.mouse.set_visible(False)
        elif after == "MISSION6_COMPLETE":
            gsm.transition("MISSION_COMPLETE"); mission_complete_timer = 0; mission_complete_fade = 0; pygame.mouse.set_visible(True)
        elif after == "MISSION7":
            gc.start_mission7(preserve_timer=True); trigger_transition("GAME"); pygame.mouse.set_visible(False)
        elif after == "MISSION7_COMPLETE":
            gsm.transition("MISSION_COMPLETE"); mission_complete_timer = 0; mission_complete_fade = 0; pygame.mouse.set_visible(True)
        elif after == "M7_RESUME":
            from missions import m7 as _m7mod  # lazy: M7-only
            _m7mod.on_cutscene_done(_M7_MID["key"])
            trigger_transition("GAME")
            pygame.mouse.set_visible(False)
        elif after == "M8_RESUME":
            from missions import m8 as _m8mod  # lazy: M8-only
            _m8mod.on_cutscene_done(_M8_MID["key"])
            if _m8_outro_pending():
                # Epilogue over: the title card's theme carries into the credits.
                cp.completed = True
                self._keep_music_for_credits = True
                gc.mission_end_time = gc.mission_end_time or _now_ms()
                interactions.clear_radio_queue()
                trigger_transition("CREDITS")
            elif (cp.current_shot or {}).get("cut_to_play"):
                gsm.transition("GAME")          # the pullout hands straight to the chase: no fade
            else:
                trigger_transition("GAME")
            pygame.mouse.set_visible(False)
        elif after == "MISSION3_BROADCAST_FAIL":
            # Fail sequence over: rebuild the wing, reset the 22:00 clock and
            # drop the player back into Slice 6. Guarded so a double _handle_end
            # (or a non-M3 cutscene reusing the tag) can't rebuild twice.
            from missions import m3
            if getattr(STATE, "active_mission", "MISSION1") == "MISSION3" \
                    and getattr(STATE, "m3_bcast_failed", False):
                m3._retry_broadcast_slice()
            trigger_transition("GAME")
            pygame.mouse.set_visible(False)
        elif after == "BRIEFING":
            start_briefing("warehouse")
            gsm.transition("BRIEFING")

    def handle_event(self, event, mouse_x, mouse_y, keys):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            ev_key = pygame.K_SPACE
        elif event.type == pygame.KEYDOWN:
            ev_key = event.key
        else:
            return
        cp = active_cutscene
        if cp is None or cp.completed:
            return
        shot = cp.current_shot
        if shot and shot.get("cinematic_controls"):
            if ev_key == pygame.K_ESCAPE:
                _mob_cut = False
                try:
                    from mobile import is_mobile as _is_mob_cut
                    _mob_cut = _is_mob_cut()
                except Exception:
                    pass
                if _mob_cut and not cp.skip_confirm and not cp.paused:
                    self._pausing = True
                    gsm.transition("PAUSED")
                    return
                if cp.skip_confirm or cp.paused:
                    cp.skip_confirm = False
                    cp.resume()
                    voice.resume()
                    if cp.finale_audio:
                        cp.finale_audio.resume()
                else:
                    cp.pause()
                    voice.pause()
                    if cp.finale_audio:
                        cp.finale_audio.pause()
                return
            if ev_key == pygame.K_RETURN:
                if cp.skip_confirm:
                    self._handle_end()
                else:
                    cp.skip_confirm = True
                    cp.pause()
                    voice.pause()
                    if cp.finale_audio:
                        cp.finale_audio.pause()
                return
            if cp.paused:
                return
        else:
            if ev_key == pygame.K_ESCAPE and not getattr(event, "repeat", False):
                self._pausing = True
                gsm.transition("PAUSED")
                return
        if shot and shot.get("no_skip"):
            # A locked line (the Old Friends exchange): SPACE moves on only once
            # the line is delivered and voiced out. ESC still pauses above so the
            # player is never locked out of leaving the game.
            if (ev_key != pygame.K_SPACE or cp.char_idx < len(shot["text"])
                    or voice.busy() or cp.elapsed_ms < shot.get("min_ms", 0)):
                return
        if ev_key != pygame.K_SPACE:
            return
        if shot is None or cp.transition_timer != 0:
            return
        if shot.get("skip_film") and cp.elapsed_ms < shot.get("min_ms", 0):
            voice.cut()                  # one press ends the whole cut (auto-advance waits for min_ms)
            self._handle_end()
            return
        if cp.char_idx < len(shot["text"]):
            cp.char_idx = len(shot["text"])
        else:
            elapsed_ms = cp.elapsed_ms
            if elapsed_ms < shot.get("min_ms", 0):
                if not shot.get("quiet_ui"):
                    audio.play("menu_hover", volume=0.12)
                return
            try:
                voice.cut()              # skipping a shot cuts its line
            except Exception:
                pass
            if cp.shot_idx < len(cp.shots) - 1:
                if not shot.get("quiet_ui"):
                    audio.play("menu_click", volume=0.3)
                if cp.use_fades and not shot.get("hard_cut"):
                    cp.transition_timer = 15  # fade out
                else:
                    cp.shot_idx += 1
                    cp.char_idx = 0
                    cp.timer = 0
                    cp.start_time = _now_ms()
                    gc.reset_dialogue_slide()
            else:
                self._handle_end()

    def update(self, dt):
        cp = active_cutscene
        if cp is not None and cp.skip_to_end and not cp.completed:
            cp.skip_to_end = False
            cp.shot_idx = len(cp.shots) - 1
            cp.transition_timer = 0
            self._handle_end()
            return
        if cp is None or cp.paused or cp.completed:
            return
        cp.timer += 1
        shot = cp.current_shot
        if shot is None:
            return
        now = _now_ms()
        if (shot.get("hard_cut_in") and cp.shot_idx == 0 and cp.seen_ms - cp.start_time < 100
                and now - cp.seen_ms > 250):
            cp.start_time = now                  # a load stall on frame one must not eat the opening
        cp.seen_ms = now
        if shot.get("needs_3d"):
            from game import topdown3d as _td  # lazy: 3D films only
            if _td.active_cam() is None:   # renderer lost mid-film
                self._handle_end()
                return
        elapsed = cp.elapsed_ms
        if shot.get("hold_skip"):                # a long film: hold SPACE, as in the Route 12 ambush
            from game import input_adapter as _ia
            keys = _ia.apply(pygame.key.get_pressed())
            if not (keys[pygame.K_SPACE] or keys[pygame.K_RETURN]):
                cp.skip_held_at = None
            elif cp.skip_held_at is None:
                cp.skip_held_at = _now_ms()
            elif _now_ms() - cp.skip_held_at > HOLD_SKIP_MS:
                from audio import voice
                voice.cut()
                cp.skip_held_at = float("inf")   # once: the fade out still updates the film
                self._handle_end()
                return
        if cp.finale_audio:
            cp.finale_audio.update(elapsed)
        cues = shot.get("cues", KO_CUT_CUES.get(shot["scene"], ()))
        for cue_idx, (ms, name, vol) in enumerate(cues):
            key = (cp.shot_idx, cue_idx)
            if elapsed >= ms and key not in cp.fired_cues:
                cp.fired_cues.add(key)
                # Mark stale cues consumed rather than blasting a backlog after
                # a suspended window. Repeated footsteps each own one cue key.
                if elapsed - ms <= 350:
                    channel = audio.play(name, volume=vol)
                    if cp.finale_audio:
                        cp.finale_audio.track(channel)
        # Timeline-owned lines: once per cue, no audio backlog after suspension.
        for idx, (ms, speaker, text, radio) in enumerate(shot.get("dialogue_events", ())):
            key = (cp.shot_idx, "dialogue", idx)
            if elapsed >= ms and key not in cp.fired_cues:
                cp.fired_cues.add(key)
                if elapsed - ms <= 350:
                    from audio import voice
                    voice.play_line(speaker, text, radio=radio)
        if shot["scene"] == "m4_arrest_screen" and 7600 <= elapsed < 9400:
            audio.duck_ambience(frames=3, factor=0.16)
        # Handle shot-to-shot transition
        if cp.transition_timer > 0:
            cp.transition_timer -= 1
            if cp.transition_timer == 8:
                cp.shot_idx += 1
                cp.char_idx = 0
                cp.timer = 0
                cp.start_time = _now_ms()
                cp.transition_timer = -12  # fade in
                gc.reset_dialogue_slide()
                return  # do not apply the old shot's text length to the new shot
        elif cp.transition_timer < 0:
            cp.transition_timer += 1
        # Explicitly authored silent takes must not freeze on their final frame
        # with no visible continue prompt. Dialogue remains player-controlled.
        if (shot.get("auto_advance") and cp.transition_timer == 0
                and elapsed >= shot.get("min_ms", 0)
                and cp.char_idx >= len(shot["text"])):
            from audio import voice as _voice
            if shot.get("scene_time_offset_ms") is not None or not _voice.busy():
                self.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE),
                                  0, 0, {})
                return
        # Typewriter effect
        if elapsed < shot.get("caption_after_ms", 0):
            cp.timer = 0
            return
        # Voice-over: once per shot, as the caption starts typing. Shots
        # tagged "radio": True (Vasile on comms, etc.) get the radio filter.
        if (cp.shot_idx, "vo") not in cp.fired_cues:
            cp.fired_cues.add((cp.shot_idx, "vo"))
            cp.vo = None
            sp = shot.get("speaker") or ""
            if shot["text"] and shot.get("scene") != "title_card":
                try:
                    from audio import voice
                    if sp or voice.find_line("NARRATOR", shot["text"]):
                        ms = voice.play_line(sp or "NARRATOR", shot["text"],
                                             radio=bool(shot.get("radio")))
                        if ms:
                            cp.vo = (cp.shot_idx, ms, bool(shot.get("radio")))
                except Exception as exc:
                    print(f"[voice] cutscene VO skipped: {exc}")
        vo = getattr(cp, "vo", None)
        if vo and vo[0] == cp.shot_idx and cp.char_idx < len(shot["text"]):
            # Voiced: the caption types over the clip (ui.speechbox pacing).
            from ui import speechbox
            age = elapsed - shot.get("caption_after_ms", 0)
            cp.char_idx = max(cp.char_idx, speechbox.reveal_count(
                shot["text"], age, vo[1], vo[2]))
        elif cp.char_idx < len(shot["text"]):
            if cp.timer >= _text_speed_interval():  # RPE6 P9 text speed (live setting)
                cp.timer = 0
                last = shot["text"][max(0, cp.char_idx - 1)]
                if last in ".!?":
                    cp.timer -= 25
                elif last in ",;:":
                    cp.timer -= 12
                elif last == "-":
                    cp.timer -= 15
                next_ch = shot["text"][cp.char_idx] if cp.char_idx < len(shot["text"]) else ""
                if not shot.get("quiet_ui"):
                    _play_typewriter_tick(next_ch, cp.char_idx, volume=0.11)
                cp.char_idx += 1

    def set_ambience(self):
        cp = active_cutscene
        if cp is None:
            return
        shot = cp.current_shot
        if shot is None:
            return
        rain_scenes = {"ocean_wide", "city_skyline", "biribel_arrival", "krap_convoy",
                       "intro_ocean", "intro_city", "intro_poster", "intro_convoy",
                       "intro_checkpoint", "intro_arrival",
                       "route12_checkpoint", "route12_tanker", "route12_aftermath",
                       "seby_pickup_body", "seby_pickup_reach", "seby_pickup_raise",
                       "m1_escape_dashboard", "m1_escape_closeup",
                       "m1_escape_truck", "m1_escape_rear", "m1_dropoff", "m1_dropoff_follow",
                       "m1_dropoff_entry", "m1_breach_card", "m1_breach_quiet",
                       "m1_breach_kick", "m1_breach_shot", "m1_breach_floor"}
        amb = {"ambient_drone"}
        if cp.after_state in ("M7_RESUME", "MISSION7_COMPLETE"):
            from missions.m7 import flow as _m7_flow  # lazy: M7-only
            _m7_flow.film_music(_M7_MID["key"] if cp.after_state == "M7_RESUME" else "outro")
            if shot["scene"] in ("m7_flashback_duty", "m7_flashback_revenge"):
                _set_ambience(set())
                return
        if cp.after_state == "M8_RESUME":
            # M8 films carry their own score and beds (m8_audio.FILM).
            from missions.m8 import m8_audio as _m8_audio  # lazy: M8-only
            _a8 = _m8_audio.instance(audio)
            if cp.paused:
                _a8.pause()
            elif cp.completed:
                _a8.bed(None)   # fading out: keep the score, do not restart the film beds
            else:
                _a8.resume()
                _a8.film(shot["scene"])
            _set_ambience(set())
            return
        if shot["scene"] == "m5_shadow_finale":
            # Dedicated stereo river/rain stem replaces the generic loops.
            _set_ambience(set() if cp.finale_audio else
                          (set() if cp.paused else {"rain", "wind"}))
            return
        if (cp.after_state in ("MISSION6", "M6_RESUME", "MISSION6_COMPLETE")
                or str(shot["scene"]).startswith("m6_")):
            if not cp.paused and not cp.completed:
                _sc = shot["scene"]
                if _sc in ("m6_insert_chase", "m6_insert_cabin",
                           "m6_insert_valley", "m6_insert_jump"):
                    audio.play_music("assets/music/ost/15_cold_iron.mp3",
                                     volume=0.30, fade_ms=1500)
                elif _sc in ("m6_insert_ground", "m6_helicopter"):
                    audio.play_music("assets/music/ost/07_whiteout.mp3",
                                     volume=0.32, fade_ms=2000)
                elif _sc in ("m6_boxcar_wide", "m6_boxcar_notebook",
                             "m6_boxcar_volkov", "m6_boxcar_biribel",
                             "m6_boxcar_exit", "m6_customs_return",
                             "m6_customs_terminal", "m6_radio_vasile",
                             "m6_radio_maru", "m6_cut_line"):
                    audio.play_music("assets/music/ost/19_paper_trail.mp3",
                                     volume=0.26, fade_ms=2000)
                elif _sc in ("m6_radio_silence", "title_card"):
                    if audio.music_name() is not None:
                        audio.fade_out_music(1200)
        if shot["scene"] == "m4_arrest_screen":
            amb = {"room_tone"} if cp.elapsed_ms < 12400 else set()
        elif shot["scene"] == "m4_maru_silhouette":
            amb = {"room_tone", "elec_hum"}
        elif shot["scene"] == "m4_roof_dawn":
            amb = {"m4_roof_air"}
        if shot["scene"] in {"m5_river_gate", "m5_ucilev_scope",
                             "m5_ucilev_reveal", "m5_ucilev_leaves", "m5_radio"}:
            amb = {"rain", "wind"}
        elif cp.after_state == "MISSION5_COMPLETE" and shot["scene"] == "title_card":
            amb = set()
        if shot["scene"] in rain_scenes:
            amb.add("rain")
            amb.add("wind")
        _set_ambience(amb)

    def render(self, surface):
        cp = active_cutscene
        if cp is None:
            return
        shot = cp.current_shot
        if shot is None:
            return
        t_ms = cp.elapsed_ms
        gc.draw_cutscene_scene(surface, shot, t_ms)
        if shot["scene"] == "title_card":
            lines = shot["text"].split("\n")
            gc.draw_typewriter_title(surface, lines, cp.char_idx)
        else:
            outdoor_rain = {"ocean_wide", "city_skyline", "biribel_arrival", "krap_convoy",
                            "route12_checkpoint", "route12_tanker", "route12_aftermath", "m1_dropoff", "m1_dropoff_follow",
                            "m1_dropoff_entry"}
            if shot["scene"] in outdoor_rain:
                draw_rain(surface, gc.rain_drops, speed_mul=1.0)
                surface.blit(_cutscene_fog, (0, 0))
                surface.blit(_cutscene_top_fog, (0, LETTER_H))
            # The finale grades its own picture; don't crush its facial detail
            # with the legacy heavy vignette or double-scan its public CRT.
            if not shot.get("self_graded"):
                draw_vignette(surface, strength=80 if shot.get("quiet_ui") else 180)
            if not shot.get("quiet_ui") and not shot.get("self_graded"):
                draw_scanlines(surface)
            if not shot.get("full_frame"):
                draw_letterbox(surface)
            if t_ms >= shot.get("caption_after_ms", 0) and not shot.get("hide_caption") and (shot["text"] or shot.get("speaker")):
                if shot.get("caption") == "box":
                    # the in-game dialogue box (name tab, pixel font, typewriter)
                    gc.draw_dialogue_box(surface, shot["speaker"], shot["text"], cp.char_idx,
                                         len(shot["text"]),
                                         can_continue=cp.char_idx >= len(shot["text"]),
                                         show_speaker=bool(shot["speaker"]))
                else:
                    gc.draw_film_caption(surface, shot["speaker"], shot["text"],
                                         typed=cp.char_idx)
            if not shot.get("self_graded"):
                _g = _advance_grain()
                if _g is not None:
                    surface.blit(_g, (0, 0))
            if shot.get("hold_skip"):
                held = 0 if cp.skip_held_at is None else max(0, _now_ms() - cp.skip_held_at)
                if held > 120 or (cp.shot_idx == 1 and t_ms < 3200):
                    tag = font_prompt.render(_T("sniper3d.skipping" if held > 120 else "sniper3d.hold_space_to_skip"), True, (110, 110, 104))
                    surface.blit(tag, (WIDTH - tag.get_width() - 24, 26))
                    pygame.draw.rect(surface, (200, 200, 190), (WIDTH - 124, 50, int(100 * min(1.0, held / HOLD_SKIP_MS)), 3))
            if shot.get("cinematic_controls"):
                from cutscenes.m5shadow3d import draw_controls
                draw_controls(surface, cp.paused, cp.skip_confirm, t_ms)
        # Shot transition fade
        if cp.fade_alpha > 0:
            fade_surf = pygame.Surface((WIDTH, HEIGHT))
            fade_surf.fill((0, 0, 0))
            fade_surf.set_alpha(cp.fade_alpha)
            surface.blit(fade_surf, (0, 0))


class _CreditsState(GameState):
    """End credits after M8's CALL OF ACARISTAN card; hands to MISSION_COMPLETE."""
    name = "CREDITS"

    def enter(self):
        from ui import credits as _credits_ui  # lazy: end-of-game only
        from missions.m8 import m8_audio as _m8_audio  # lazy: M8-only
        if _m8_audio.AUDIO is not None:
            _m8_audio.AUDIO.film_end()
        _credits_ui.begin()
        self._exiting = False
        self._faded_music = False
        pygame.mouse.set_visible(False)

    def exit(self):
        if not self._faded_music:
            audio.fade_out_music(900)
        _set_ambience(set())

    def handle_event(self, event, mouse_x, mouse_y, keys):
        from ui import credits as _credits_ui  # lazy: end-of-game only
        if not self._exiting and _credits_ui.handle_event(event) in ("skip", "done"):
            self._finish()

    def _finish(self):
        self._exiting = True
        if not self._faded_music:
            self._faded_music = True
            audio.fade_out_music(1200)
        trigger_transition("MISSION_COMPLETE")
        pygame.mouse.set_visible(True)

    def update(self, dt):
        if self._exiting:
            return
        from ui import credits as _credits_ui  # lazy: end-of-game only
        res = _credits_ui.update(dt, pygame.key.get_pressed())
        if res == "fade_music" and not self._faded_music:
            self._faded_music = True
            audio.fade_out_music(1400)
        elif res == "done":
            self._finish()

    def set_ambience(self):
        _set_ambience(set())
        if not self._faded_music:
            from missions.m8 import m8_audio as _m8_audio  # lazy: M8-only
            _m8_audio.music(audio, "title")

    def render(self, surface):
        from ui import credits as _credits_ui  # lazy: end-of-game only
        _credits_ui.draw(surface)
        _g = _advance_grain()
        if _g is not None:
            surface.blit(_g, (0, 0))


class _BriefingState(GameState):
    name = "BRIEFING"

    def exit(self):
        audio.fade_out_music(900)

    def handle_event(self, event, mouse_x, mouse_y, keys):
        if (
            (event.type == pygame.KEYDOWN and event.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_e, pygame.K_ESCAPE))
            or (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1)
        ):
            finish_briefing()

    def update(self, dt):
        global briefing_timer
        briefing_timer += 1
        if briefing_timer >= BRIEFING_DURATION:
            finish_briefing()

    def set_ambience(self):
        _set_ambience({"ambient_drone"})
        audio.play_music("assets/music/ost/19_paper_trail.mp3", volume=0.24, fade_ms=1500)

    def render(self, surface):
        draw_briefing_screen()


class _WalkState(GameState):
    name = "WALK"

    def handle_event(self, event, mouse_x, mouse_y, keys):
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            gsm.transition("PAUSED")
        if (
            (event.type == pygame.KEYDOWN and event.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_e))
            or (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1)
        ) and gc.walk_dialogue_active:
            if gc.walk_dialogue_char_idx < len(gc.walk_dialogue_text):
                gc.walk_dialogue_char_idx = len(gc.walk_dialogue_text)
            else:
                gc.walk_dialogue_active = False
            return
        if event.type == pygame.KEYDOWN and event.key == pygame.K_e:
            gc.handle_walk_interact()

    def update(self, dt):
        # NOTE: Do NOT update _frozen_cx/_frozen_cy here. The walking sim
        # camera coords don't correspond to the game map, so if PAUSED is
        # entered from WALK, rendering with those coords on game_draw()
        # would show black void / garbled tiles. Instead, PAUSED from WALK
        # draws via gc.draw_walking_sim().
        _cx, _cy, complete = gc.update_walking_sim(keys)
        if complete:
            start_cutscene(gc.cutscene2_shots, "BRIEFING", use_fades=False)
            trigger_transition("CUTSCENE")

    def set_ambience(self):
        _set_ambience({"ambient_drone", "rain", "wind"})

    def render(self, surface):
        gc.draw_walking_sim()
        _g = _advance_grain()
        if _g is not None:
            surface.blit(_g, (0, 0))


def _apply_equipped_look():
    """Dress the campaign player in whatever the Outfitter has equipped.

    Applied from the GAME state rather than at the dozen Player(...) sites,
    because this is the one point every mission passes through and because
    set_appearance() is safe to re-run on a live sprite. Never raises: a
    cosmetic loadout that cannot be read must not stop a mission from starting.

    The walking sim deliberately does not call this - it is a shirtless
    prologue, and arriving in purchased gear would be a continuity error the
    player would notice before the gear matters.
    """
    player = getattr(STATE, "player", None)
    if player is None:
        return
    try:
        player.set_appearance(profile_store.equipped())
    except Exception as exc:
        print("Equipped look not applied: %s" % exc)


class _GameState_(GameState):
    name = "GAME"

    @staticmethod
    def _egg3d_live():
        """True while the 3D '666' safe scare owns the screen: the world is frozen under it.

        Kept on the class (not module level) because tools/m5_finale_cut_check.py
        builds _GameState_ from its AST alone."""
        try:
            from ui import hud  # lazy: hud loads after this class
            return hud.safe_666_3d_live()
        except Exception:
            return False

    def enter(self):
        global _frozen_cx, _frozen_cy
        _apply_equipped_look()
        if getattr(gc, "active_mission", "MISSION1") == "MISSION3":
            from missions.m3 import flow as _m3_flow  # lazy: M3-only
            if _m3_flow.land_transition():   # the fade-in must show the new wing
                _frozen_cx, _frozen_cy = STATE.camera_x, STATE.camera_y
                self._cam_interp_ready = False
        if getattr(gc, "active_mission", "MISSION1") == "MISSION0" \
                and getattr(STATE, "m0_3d_active", False):
            try:
                from missions import m0 as _m0_mod  # lazy: M0-only
                _m0_mod.set_paused(False)
            except Exception:
                pass
        if getattr(gc, "active_mission", "MISSION1") == "MISSION6" \
                and getattr(STATE, "m6_yard_active", False):
            try:
                from missions.m6 import yard3d as _m6_yard  # lazy: M6-only
                _m6_yard.set_paused(False)
            except Exception:
                pass
        if getattr(gc, "active_mission", "MISSION1") == "MISSION6" \
                and getattr(STATE, "m6_train_active", False):
            try:
                from missions.m6 import train3d as _m6_train  # lazy: M6-only
                _m6_train.set_paused(False)
            except Exception:
                pass
        if getattr(gc, "active_mission", "MISSION1") == "MISSION7" \
                and getattr(STATE, "m7_raid_active", False):
            try:
                from missions.m7 import raid3d as _m7_raid  # lazy: M7-only
                _m7_raid.set_paused(False)
            except Exception:
                pass
        if getattr(gc, "active_mission", "MISSION1") == "MISSION8" \
                                 and (getattr(STATE, "m8_trap_active", False)
                      or getattr(STATE, "m8_kill_active", False)
                      or getattr(STATE, "m8_chase_active", False)
                      or getattr(STATE, "m8_mansion_active", False)
                      or getattr(STATE, "m8_flight_active", False)
                      or getattr(STATE, "m8_ridge_active", False)):
            try:
                from missions.m8 import flow as _m8_flow  # lazy: M8-only
                _m8_flow.scene_pause(False)
            except Exception:
                pass

    def handle_event(self, event, mouse_x, mouse_y, keys):
        if self._egg3d_live():
            return  # the 666 scare owns the screen: no input reaches the world
        # Mission 3 interrogation phase
        if getattr(gc, "active_mission", "MISSION1") == "MISSION3":
            _m3_stage = getattr(gc, "mission3_stage", "interrogation")
            _is_escape = (event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE)
            if _m3_stage == "interrogation" and not _is_escape:
                try:
                    from missions import m3
                    m3.handle_event(event)
                except ImportError:
                    pass
                return
            elif _m3_stage == "interrogation" and _is_escape:
                gsm.transition("PAUSED")
                return

        # Mission 4 liaison dialogue owns the keyboard while the meet is up
        # (Enter/Space advance + confirm, arrows move the choice highlight).
        if getattr(gc, "active_mission", "MISSION1") == "MISSION4" \
                and getattr(STATE, "m4_dialogue_active", False):
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                gsm.transition("PAUSED")
                return
            try:
                from missions import m4
                m4.handle_dialogue_event(event)
            except ImportError:
                pass
            return

        # Mission 5 first-person [E] look: any key or click closes it (ESC too -
        # it is a glance, not a menu), and nothing else sees the event.
        if getattr(gc, "active_mission", "MISSION1") == "MISSION5":
            try:
                from missions import m5
                if m5.inspect_active():
                    m5.handle_inspect_event(event)
                    return
            except ImportError:
                pass

        # Mission 5 typewriter dialogue (Maru in the back office) owns the
        # keyboard while it is up - Enter/Space/E snap the line, then advance.
        if getattr(gc, "active_mission", "MISSION1") == "MISSION5" \
                and getattr(STATE, "m5_dialogue_active", False):
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                gsm.transition("PAUSED")
                return
            try:
                from missions import m5
                m5.handle_dialogue_event(event)
            except ImportError:
                pass
            return
        if getattr(gc, "active_mission", "MISSION1") == "MISSION0" \
                and getattr(STATE, "m0_3d_active", False) \
                and not getattr(STATE, "m0_briefing_active", False):
            # Depot 114 3D owns mouse look and combat keys; ESC pauses.
            from missions import m0 as _m0_mod  # lazy: M0-only
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                _m0_mod.set_paused(True)
                gsm.transition("PAUSED")
                return
            try:
                _m0_mod.handle_event(event)
            except Exception:
                pass
            return
        if getattr(gc, "active_mission", "MISSION1") == "MISSION7" \
                and getattr(STATE, "m7_raid_active", False):
            # The raid owns the mouse and keyboard; ESC pauses.
            from missions.m7 import raid3d as _m7_raid  # lazy: M7-only
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                _m7_raid.set_paused(True)
                gsm.transition("PAUSED")
                return
            try:
                _m7_raid.handle_event(event)
            except Exception:
                pass
            return
        if getattr(gc, "active_mission", "MISSION1") == "MISSION8" \
                                 and (getattr(STATE, "m8_trap_active", False)
                      or getattr(STATE, "m8_kill_active", False)
                      or getattr(STATE, "m8_chase_active", False)
                      or getattr(STATE, "m8_mansion_active", False)
                      or getattr(STATE, "m8_flight_active", False)
                      or getattr(STATE, "m8_ridge_active", False)):
            # The trap/gantry fight and the kill own the mouse and keyboard; ESC pauses.
            from missions.m8 import flow as _m8_flow  # lazy: M8-only
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                _m8_flow.scene_pause(True)
                gsm.transition("PAUSED")
                return
            try:
                _m8_flow.scene_event(event)
            except Exception:
                pass
            return
        if getattr(gc, "active_mission", "MISSION1") == "MISSION8" \
                and event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            gsm.transition("PAUSED")  # beats: ESC pauses, ENTER is polled by the beat
            return
        if getattr(gc, "active_mission", "MISSION1") == "MISSION6":
            if getattr(STATE, "m6_yard_active", False):
                # The yard fight owns the mouse and keyboard; ESC pauses.
                from missions.m6 import yard3d as _m6_yard  # lazy: M6-only
                if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    _m6_yard.set_paused(True)
                    gsm.transition("PAUSED")
                    return
                try:
                    _m6_yard.handle_event(event)
                except Exception:
                    pass
                return

            if getattr(STATE, "m6_train_active", False):
                # The interactive train owns the mouse and keyboard.  Route
                # before the global shoot/interact block so clicks never leak
                # into the top-down weapon.  ESC is the normal pause.
                if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    try:
                        from missions.m6 import train3d as _m6_train  # lazy: M6-only
                        _m6_train.set_paused(True)
                    except ImportError:
                        pass
                    gsm.transition("PAUSED")
                    return
                try:
                    from missions.m6 import train3d as _m6_train  # lazy: M6-only
                    _m6_train.handle_event(event)
                except Exception:
                    pass
                return

        # Mission 2 intel cards
        if getattr(gc, "active_mission", "MISSION1") == "MISSION2" and getattr(gc, "mission2_card", None):
            if (
                (event.type == pygame.KEYDOWN and event.key in (pygame.K_e, pygame.K_SPACE, pygame.K_RETURN, pygame.K_ESCAPE))
                or (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1)
            ):
                gc.handle_interact()
            return

        # Upload OS (M2 evidence terminal + M3 broadcast station PC)
        if getattr(gc, "active_mission", "MISSION1") in ("MISSION2", "MISSION3"):
            try:
                from ui import upload_os
                if upload_os.is_upload_os_active():
                    if upload_os.handle_upload_os_event(event) == "pause":
                        gsm.transition("PAUSED")
                    return
            except ImportError:
                pass

        # Mission 3 crafting overlay
        if getattr(gc, "active_mission", "MISSION1") == "MISSION3":
            try:
                from missions import m3
                if m3.is_crafting_active():
                    if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                        gsm.transition("PAUSED")
                        return
                    m3.handle_crafting_event(event)
                    return
            except ImportError:
                pass

        # Touch/click tap-to-advance for M0 briefing, M7 farm dialogue, and M8 beats.
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            _am = getattr(gc, "active_mission", "MISSION1")
            if _am == "MISSION0" and getattr(STATE, "m0_briefing_active", False):
                STATE._m0_tap_advance = True
                return
            if _am == "MISSION7" and getattr(STATE, "m7_farm_dialogue_active", False):
                STATE._m7_tap_advance = True
                return
            if _am == "MISSION8" and not (
                getattr(STATE, "m8_trap_active", False)
                or getattr(STATE, "m8_kill_active", False)
                or getattr(STATE, "m8_chase_active", False)
                or getattr(STATE, "m8_mansion_active", False)
                or getattr(STATE, "m8_flight_active", False)
                or getattr(STATE, "m8_ridge_active", False)
            ):
                STATE._m8_beat_tap = True
                return

        # Mission 2 authored beats lock player actions
        if getattr(gc, "active_mission", "MISSION1") == "MISSION2" and getattr(gc, "blocks_player_actions", lambda: False)():
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                gsm.transition("PAUSED")
            return

        if gc.active_read_note:
            if (
                (event.type == pygame.KEYDOWN and event.key in (pygame.K_SPACE, pygame.K_e, pygame.K_RETURN, pygame.K_ESCAPE))
                or (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1)
            ):
                gc.dismiss_note()
        elif gc.safe_keypad_active:
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                gc.handle_keypad_click(get_scaled_mouse())
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    gc.safe_keypad_active = False
                    pygame.mouse.set_visible(False)
                else:
                    gc.handle_keypad_keypress(event.key)
        elif getattr(STATE, "_m1_standoff", None):
            # WP6 standoff freeze: no actions, only minimap and pause.
            if event.type == pygame.KEYDOWN and event.key == pygame.K_m:
                gc.show_minimap = not gc.show_minimap
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                gsm.transition("PAUSED")
        else:
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if gc.truck_hotwiring:
                    gc.handle_hotwire_click(get_scaled_mouse())
                else:
                    gc.handle_shoot()
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 3:
                if not gc.truck_hotwiring:
                    gc.handle_throw_bottle()
            if event.type == pygame.KEYDOWN and event.key == pygame.K_g:
                gc.handle_throw_bottle()
            if event.type == pygame.KEYDOWN and event.key == pygame.K_r:
                gc.start_reload()
            if event.type == pygame.KEYDOWN and event.key == pygame.K_q:
                if getattr(STATE, "active_mission", "") == "MISSION1":
                    from missions.m1.stealth import throw_brick  # lazy: M1 only
                    throw_brick()
                else:
                    gc.switch_weapon()
            if event.type == pygame.KEYDOWN and event.key == pygame.K_e:
                if gc.truck_hotwiring:
                    gc.handle_hotwire_press()
                else:
                    gc.handle_interact()
            if event.type == pygame.KEYDOWN and event.key == pygame.K_v:
                gc.handle_melee()
            if event.type == pygame.KEYDOWN and event.key == pygame.K_m:
                gc.show_minimap = not gc.show_minimap
            if event.type == pygame.KEYDOWN and event.key == pygame.K_F9:
                from core.dev_jumps import is_dev_mode as _is_dev_mode
                if _is_dev_mode():
                    gc.debug_jump_to_exfil()
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                gsm.transition("PAUSED")

    def update(self, dt):
        global _frozen_cx, _frozen_cy, mission_complete_timer, mission_complete_fade

        if self._egg3d_live():
            return  # the world holds still under the 666 scare
        if gc.request_death_screen:
            gc.request_death_screen = False
            if not gc.mission_end_time:
                gc.mission_end_time = _now_ms()
            if hasattr(STATE, 'mission2_card'):
                STATE.mission2_card = None
            gsm.transition("DEATH")
            pygame.mouse.set_visible(True)
            menu.reset_death_animation()
            return

        if gc.request_notebook_inspect:
            gsm.transition("NOTEBOOK_INSPECT")
            gc.request_notebook_inspect = False
            pygame.mouse.set_visible(True)
            from ui import hud; hud.reset_notebook_inspect()
            return

        # Trailer bot injects aim + WASD before the sim steps (AI 1).
        # Uses keys_eff (not rebinding `keys`) because `keys` is a
        # module-global read here - rebinding the name would make it a
        # method-local and raise UnboundLocalError on the RHS read.
        keys_eff = keys
        try:
            from tools import trailer_bot as _bot
            if _bot.is_active():
                keys_eff, _ = _bot.tick_bot(keys_eff)
        except Exception:
            pass
        # RPE6 Phase 0: dev-only input recorder (ACA_RECORD_INPUT=<file>);
        # read-only, a no-op unless the env flag is set.
        if _input_recorder.enabled():
            _input_recorder.record(keys_eff, (mouse_x, mouse_y), get_mouse_pressed()[0])
        cx, cy = gc.game_update(keys_eff)
        # Live render camera (follow + shake + kick): GAME.render draws every
        # frame from this, so gunfire/explosion shake actually reaches the
        # screen. Frozen states (pause/death/notebook/settings) read the
        # shake-free STATE.camera_x/y directly instead, so they never sit on
        # a mid-kick frame.
        if not getattr(self, "_cam_interp_ready", False) or abs(cx - _frozen_cx) > 96 or abs(cy - _frozen_cy) > 96:
            self._prev_cx, self._prev_cy = cx, cy
        else:
            self._prev_cx, self._prev_cy = _frozen_cx, _frozen_cy
        _frozen_cx, _frozen_cy = cx, cy
        self._cam_interp_ready = True

        if getattr(gc, "request_mission2_ending", False):
            gc.request_mission2_ending = False
            start_cutscene(gc.mission2_ending_shots, "MISSION2_COMPLETE", use_fades=True)
            trigger_transition("CUTSCENE")
            pygame.mouse.set_visible(True)
        elif getattr(gc, "request_mission3_ending", False):
            gc.request_mission3_ending = False
            start_cutscene(gc.mission3_ending_shots, "MISSION3_COMPLETE", use_fades=True)
            trigger_transition("CUTSCENE")
            pygame.mouse.set_visible(True)
        elif getattr(STATE, "_m1_breach_film", False):
            STATE._m1_breach_film = False
            start_cutscene(gc.breach_shots, "M1_RESUME", use_fades=False)
            gsm.transition("CUTSCENE")
        elif getattr(gc, "request_mission4_ending", False):
            gc.request_mission4_ending = False
            start_cutscene(gc.mission4_ending_shots, "MISSION4_COMPLETE", use_fades=True)
            trigger_transition("CUTSCENE")
            pygame.mouse.set_visible(True)
        elif getattr(gc, "request_mission5_ending", False):
            gc.request_mission5_ending = False
            if gc.mission5_ending_shots:
                start_cutscene(gc.mission5_ending_shots, "MISSION5_COMPLETE", use_fades=True)
                trigger_transition("CUTSCENE")
            else:
                # Finale cut for a clean rebuild. Never enter an empty
                # CutscenePlayer: it has no shot and would strand the game.
                interactions.clear_radio_queue()
                gsm.transition("MISSION_COMPLETE")
                mission_complete_timer = 0
                mission_complete_fade = 0
            pygame.mouse.set_visible(True)
        elif getattr(gc, "request_mission6_ending", False):
            gc.request_mission6_ending = False
            _start_m6_cutscene(gc.mission6_ending_shots, "MISSION6_COMPLETE"); pygame.mouse.set_visible(True)
        elif _m0_outro_pending():
            from missions import m0 as _m0mod  # lazy: see _m0_outro_pending
            start_cutscene(_m0mod.outro_shots(), "MISSION_COMPLETE", use_fades=True)
            trigger_transition("CUTSCENE")
            pygame.mouse.set_visible(True)
        elif _m7_outro_pending():
            from missions import m7 as _m7mod  # lazy: see _m7_outro_pending
            _m7_outro_shots = _m7mod.outro_shots()
            if _m7_outro_shots:
                try:
                    from cutscenes import m7flashback as _m7fb  # lazy: M7 outro only
                    _m7fb.prepare(getattr(STATE, "m8_route", None))
                except Exception:
                    pass
                start_cutscene(_m7_outro_shots, "MISSION7_COMPLETE", use_fades=True)
                if _m7_outro_shots[0].get("hard_cut_in"):
                    gsm.transition("CUTSCENE")
                else:
                    trigger_transition("CUTSCENE")
                pygame.mouse.set_visible(False)
            else:
                gsm.transition("MISSION_COMPLETE"); mission_complete_timer = 0; mission_complete_fade = 0; pygame.mouse.set_visible(True)
        elif _m8_outro_pending():
            # beats.py epilogue fallback: the game ends, so roll the credits first.
            gc.mission_end_time = gc.mission_end_time or _now_ms()
            interactions.clear_radio_queue()
            trigger_transition("CREDITS")
        elif _m7_film_pending():
            from missions import m7 as _m7mod  # lazy: see _m7_outro_pending
            start_cutscene(_m7mod.film_shots(_M7_MID["key"]), "M7_RESUME", use_fades=True)
            trigger_transition("CUTSCENE")
        elif _m8_film_pending():
            from missions import m8 as _m8mod  # lazy: see _m8_film_pending
            _m8_shots = _m8mod.film_shots(_M8_MID["key"])
            start_cutscene(_m8_shots, "M8_RESUME", use_fades=True)
            if _m8_shots and _m8_shots[0].get("hard_cut_in"):
                gsm.transition("CUTSCENE")
            else:
                trigger_transition("CUTSCENE")
        elif _m5_mid_cut_key():
            from missions.m5.meta import M5_MID_CUTSCENES  # lazy: M5-only data
            _M5_MID["key"] = _m5_mid_cut_key()
            from core.state import STATE as _st5  # lazy: see _m5_mid_cut_key
            _st5.request_m5_cutscene = None
            start_cutscene(M5_MID_CUTSCENES[_M5_MID["key"]], "M5_RESUME", use_fades=True)
            trigger_transition("CUTSCENE")
        elif _m6_mid_cut_key():
            from missions.m6.meta import M6_MID_CUTSCENES  # lazy: M6-only data
            _M6_MID["key"] = _m6_mid_cut_key()
            from core.state import STATE as _st6  # lazy: see _m6_mid_cut_key
            _st6.request_m6_cutscene = None
            _m6_shots = M6_MID_CUTSCENES[_M6_MID["key"]]
            start_cutscene(_m6_shots, "M6_RESUME", use_fades=True)
            if _m6_shots and _m6_shots[0].get("hard_cut_in"):
                gsm.transition("CUTSCENE")
            else:
                trigger_transition("CUTSCENE")
        elif getattr(gc, "request_seby_pickup_cutscene", False):
            gc.request_seby_pickup_cutscene = False
            start_cutscene(gc.seby_pickup_shots, "GAME", use_fades=True)
            trigger_transition("CUTSCENE")
            pygame.mouse.set_visible(True)
        elif getattr(gc, "request_k9_pickup_cutscene", False):
            gc.request_k9_pickup_cutscene = False
            start_cutscene(gc.k9_pickup_shots, "GAME", use_fades=True)
            trigger_transition("CUTSCENE")
            pygame.mouse.set_visible(True)
        elif getattr(STATE, "request_vostral_pickup_cutscene", False):
            STATE.request_vostral_pickup_cutscene = False
            start_cutscene(gc.vostral_pickup_shots, "GAME", use_fades=True)
            trigger_transition("CUTSCENE")
            pygame.mouse.set_visible(True)
        elif getattr(STATE, "request_volkov_mags_cutscene", False):
            STATE.request_volkov_mags_cutscene = False
            # Grant two spare mags to whatever Biribel is currently carrying.
            if STATE.current_weapon == "k9_smg":
                STATE.k9_spare_mags = getattr(STATE, "k9_spare_mags", 0) + 2
            elif STATE.current_weapon == "pistol":
                STATE.spare_mags = getattr(STATE, "spare_mags", 0) + 2
            start_cutscene(gc.volkov_mags_shots, "GAME", use_fades=True)
            trigger_transition("CUTSCENE")
            pygame.mouse.set_visible(True)
        elif getattr(gc, "request_escape_cutscene", False):
            gc.request_escape_cutscene = False
            # WP2: the M1 escape cut is a timeline (m1.escape), not a frame
            # counter. It ends on the results screen, which chains the M2 intro.
            start_cutscene(gc.escape_shots, "MISSION_COMPLETE", use_fades=False)
            gsm.transition("CUTSCENE")
            pygame.mouse.set_visible(False)
        elif getattr(gc, "request_chair_break_cutscene", False):
            gc.request_chair_break_cutscene = False
            # Set state mutations for the breakout.
            STATE.mission3_chair_broken = True
            STATE.player_disarmed = False
            STATE.mission3_weapon = "chair_leg"
            start_cutscene(gc.chair_break_shots, "GAME", use_fades=True)
            trigger_transition("CUTSCENE")
            pygame.mouse.set_visible(True)
        elif getattr(STATE, "request_service_transition_cutscene", False):
            STATE.request_service_transition_cutscene = False
            start_cutscene(gc.service_transition_shots, "GAME", use_fades=True)
            trigger_transition("CUTSCENE")
            pygame.mouse.set_visible(True)
        elif getattr(STATE, "request_vent_cutscene", False):
            STATE.request_vent_cutscene = False
            start_cutscene(gc.vent_escape_shots, "GAME", use_fades=True)
            trigger_transition("CUTSCENE")
            pygame.mouse.set_visible(True)
        elif getattr(STATE, "request_archives_transition_cutscene", False):
            STATE.request_archives_transition_cutscene = False
            start_cutscene(gc.archives_transition_shots, "GAME", use_fades=True)
            trigger_transition("CUTSCENE")
            pygame.mouse.set_visible(True)
        elif getattr(STATE, "request_ko_transition_cutscene", False):
            STATE.request_ko_transition_cutscene = False
            from core.interactions import clear_radio_queue
            clear_radio_queue()
            start_cutscene(gc.ko_transition_shots, "GAME", use_fades=True)
            trigger_transition("CUTSCENE")
            pygame.mouse.set_visible(True)
        elif getattr(STATE, "request_broadcast_transition_cutscene", False):
            STATE.request_broadcast_transition_cutscene = False
            from core.interactions import clear_radio_queue
            clear_radio_queue()
            start_cutscene(gc.broadcast_transition_shots, "GAME", use_fades=True)
            trigger_transition("CUTSCENE")
            pygame.mouse.set_visible(True)
        elif getattr(STATE, "request_mission3_fail_cutscene", False):
            # 22:00 landed before the file did. Play the fail sequence, then
            # hand control back so _CutsceneState._handle_end retries the
            # slice (_retry_broadcast_slice). Without this the wing used to
            # sit frozen with "Retry Slice 6" and no way to act on it.
            STATE.request_mission3_fail_cutscene = False
            from core.interactions import clear_radio_queue
            clear_radio_queue()
            start_cutscene(gc.broadcast_fail_shots,
                           "MISSION3_BROADCAST_FAIL", use_fades=True)
            trigger_transition("CUTSCENE")
            pygame.mouse.set_visible(True)

    def set_ambience(self):
        mission = getattr(gc, "active_mission", "MISSION1")
        if mission == "MISSION2":
            _set_ambience({"ambient_drone", "rain", "wind"})
        elif mission == "MISSION4":
            # The Aftermath: same rain-slick night-city bed as M2's exterior
            # (the curfew capital is open air; rain_inside + wind gusts are
            # layered per-frame from core.ambience for MISSION4).
            _set_ambience({"ambient_drone", "rain", "wind"})
        elif mission == "MISSION5":
            # Martial Law: the Lower Quarter is open air and raining, but the
            # print works and the tunnel are indoors, where the exterior bed
            # reads as a leak. set_ambience() runs every frame and
            # _set_ambience() is diff-based, so the stage switch swaps the
            # loops for free. M5 is deliberately NOT in ambience.RAIN_MISSIONS:
            # the roof-rain layer would follow the player underground.
            from missions.m5.meta import STAGE_QUARTER as _m5_exterior
            if getattr(STATE, "mission5_stage", None) == _m5_exterior:
                _set_ambience({"ambient_drone", "rain", "wind"})
            else:
                _set_ambience({"ambient_drone"})
        elif mission == "MISSION6":
            _set_ambience({"ambient_drone", "wind"})
        elif mission == "MISSION8":
            # The 3D scenes run their own beds (m8_audio.BEDS); this is the score.
            from missions.m8 import flow as _m8_flow  # lazy: M8-only
            _m8_flow.music_tick()
            _set_ambience(set())
        elif mission == "MISSION7":
            # Daylight farm stages carry the score (m7 flow.STAGE_MUSIC); the
            # drone is a night/raid bed and reads gloomy under it.
            from missions.m7 import flow as _m7_flow  # lazy: M7-only
            _m7_flow.music_tick()
            if getattr(STATE, "mission7_stage", "") in ("chores", "prep"):
                _set_ambience({"wind"})
            else:
                _set_ambience({"ambient_drone", "wind"})
        elif mission == "MISSION1":
            # Street band (rows 0-9): the exterior rain + wind loops. Inside, the
            # per-frame layers in core.ambience carry rain_inside / elec_hum / drips.
            # _set_ambience() is diff-based, so crossing the wall line swaps cleanly.
            p = STATE.player
            _set_ambience(ambience.exterior_bed(mission, p.rect.centery) if p else set())
        else:
            _set_ambience(set())

    def render(self, surface):
        if self._egg3d_live():
            gc.draw_safe_keypad()  # the 3D scare replaces the whole picture
            return
        rcx, rcy = _frozen_cx, _frozen_cy
        if (getattr(self, "_cam_interp_ready", False)
                and not _fixedstep.is_enabled()
                and os.environ.get("ACA_FREEZE", "") != "1"
                and os.environ.get("ACA_NO_INTERP", "") != "1"):
            alpha = _rpe6_config._engine_app.clock.alpha
            rcx = self._prev_cx + (_frozen_cx - self._prev_cx) * alpha
            rcy = self._prev_cy + (_frozen_cy - self._prev_cy) * alpha
        gc.game_draw(rcx, rcy)
        _g = _advance_grain()
        if _g is not None:
            surface.blit(_g, (0, 0))
        gc.draw_desk_note()
        gc.draw_safe_keypad()
        # NOTE: the reticle is no longer drawn here. It moved to the main loop
        # (hud.draw_crosshair, right after the state render pass) so it also
        # survives pause/settings/death/report. Drawing it here as well would
        # double-blit it and double-decay STATE.crosshair_kick.


class _NotebookInspectState(GameState):
    name = "NOTEBOOK_INSPECT"

    def handle_event(self, event, mouse_x, mouse_y, keys):
        if (
            (event.type == pygame.KEYDOWN and event.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_e, pygame.K_ESCAPE))
            or (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1)
        ):
            gsm.transition("GAME")
            pygame.mouse.set_visible(False)

    def update(self, dt):
        pass

    def set_ambience(self):
        _set_ambience(set())

    def render(self, surface):
        gc.game_draw(STATE.camera_x, STATE.camera_y)
        gc.draw_notebook_inspection()


class _PausedState(GameState):
    name = "PAUSED"
    _return_to = "GAME"  # Snapshot of the state we came from

    def enter(self):
        # Snapshot the previous state only when entering pause fresh.
        # Returning from SETTINGS must keep the original gameplay state
        # (otherwise RESUME / ESC bounces back to SETTINGS -> MENU).
        if gsm.previous_name not in ("SETTINGS", "PAUSED", ""):
            _PausedState._return_to = gsm.previous_name
            try:
                voice.pause()           # keep VO/screams in sync with the frozen scene
            except Exception:
                pass
            if _PausedState._return_to == "CUTSCENE" and active_cutscene is not None:
                active_cutscene.pause()
                if active_cutscene.finale_audio:
                    active_cutscene.finale_audio.pause()
        menu.pause_buttons[2].text = (
            "SKIP CUTSCENE" if _PausedState._return_to == "CUTSCENE" else "RESTART MISSION"
        )

    def handle_event(self, event, mouse_x, mouse_y, keys):
        global _settings_return_to
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            if not getattr(event, "repeat", False):
                if _PausedState._return_to == "CUTSCENE" and active_cutscene is not None:
                    active_cutscene.resume()
                    if active_cutscene.finale_audio:
                        active_cutscene.finale_audio.resume()
                voice.resume()
                gsm.transition(_PausedState._return_to)
                pygame.mouse.set_visible(False)
            return
        if menu.pause_buttons[0].is_clicked(event, (mouse_x, mouse_y)):
            if _PausedState._return_to == "CUTSCENE" and active_cutscene is not None:
                active_cutscene.resume()
                if active_cutscene.finale_audio:
                    active_cutscene.finale_audio.resume()
            voice.resume()
            gsm.transition(_PausedState._return_to)
            pygame.mouse.set_visible(False)
        elif menu.pause_buttons[1].is_clicked(event, (mouse_x, mouse_y)):
            _settings_return_to = "PAUSED"
            gsm.transition("SETTINGS")
        elif menu.pause_buttons[2].is_clicked(event, (mouse_x, mouse_y)):
            if _PausedState._return_to == "CUTSCENE":
                cp = active_cutscene
                shot = cp.current_shot if cp is not None else None
                if cp is not None and not (shot and shot.get("no_skip")):
                    cp.resume()
                    if cp.finale_audio:
                        cp.finale_audio.resume()
                    try:
                        voice.stop()
                    except Exception:
                        pass
                    cp.skip_to_end = True
                    gsm.transition("CUTSCENE")
                    pygame.mouse.set_visible(False)
                else:
                    audio.play("empty_click", volume=0.3)
            else:
                gc.restart_current_mission()
                gsm.transition("GAME")
                pygame.mouse.set_visible(False)
                menu.reset_death_animation()
        elif menu.pause_buttons[3].is_clicked(event, (mouse_x, mouse_y)):
            if _PausedState._return_to == "CUTSCENE" and active_cutscene is not None:
                if active_cutscene.finale_audio:
                    active_cutscene.finale_audio.stop()
                active_cutscene.completed = True
            audio.hard_stop()            # cut right away, not after the fade
            trigger_transition("MENU")

    def update(self, dt):
        pass

    def set_ambience(self):
        _set_ambience(set())

    def render(self, surface):
        # Draw the correct background based on where we came from.
        # WALK uses its own renderer; GAME/NOTEBOOK_INSPECT use game_draw.
        if _PausedState._return_to == "CUTSCENE":
            if active_cutscene is not None and active_cutscene.current_shot is not None:
                gc.draw_cutscene_scene(surface, active_cutscene.current_shot, active_cutscene.elapsed_ms)
            else:
                surface.fill((6, 7, 9))
        elif _PausedState._return_to == "WALK":
            gc.draw_walking_sim()
        else:
            gc.game_draw(STATE.camera_x, STATE.camera_y)
        _g = _advance_grain()
        if _g is not None:
            surface.blit(_g, (0, 0))
        menu.draw_pause_menu()


class _DeathState(GameState):
    name = "DEATH"

    def handle_event(self, event, mouse_x, mouse_y, keys):
        if (getattr(STATE, "active_mission", "MISSION1") == "MISSION3"
                and getattr(STATE, "m3_black_ledger_death_active", False)
                and hasattr(menu, "black_ledger_death_buttons_ready")
                and not menu.black_ledger_death_buttons_ready()):
            return
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            if not getattr(event, "repeat", False):
                trigger_transition("MENU")
                menu.reset_death_animation()
            return

        if menu.death_buttons[0].is_clicked(event, (mouse_x, mouse_y)):
            try:
                gc.restart_current_mission()
            except Exception as _restart_err:
                import traceback
                traceback.print_exc()
                # Save the checkpoint flag BEFORE the fallback - start_mission2()
                # calls STATE.reset() which clears mission2_checkpoint_reached to
                # False. Without this, a failed checkpoint respawn (e.g.
                # _explode_tanker threw) cascades into a permanent loss of the
                # checkpoint: the fallback does a full start_mission2() (clearing
                # the flag), and every subsequent death also does a full restart
                # instead of a checkpoint respawn. We restore the flag after the
                # fallback so the next death uses the checkpoint.
                _checkpoint_was_reached = getattr(STATE, "mission2_checkpoint_reached", False)
                try:
                    if getattr(STATE, "active_mission", "MISSION1") == "MISSION2":
                        from missions import m2
                        # If the checkpoint was reached, retry the checkpoint
                        # respawn before falling back to a full mission restart.
                        # The first failure (inside restart_current_mission →
                        # start_mission2_checkpoint) may have been transient
                        # (audio state, partial initialization race). The retry
                        # calls start_mission2_checkpoint() which re-runs
                        # start_mission2() (STATE.reset + full init) so STATE
                        # is clean - this isn't retrying on corrupted state.
                        _checkpoint_retry_ok = False
                        if _checkpoint_was_reached:
                            try:
                                m2.start_mission2_checkpoint(preserve_timer=False)
                                _checkpoint_retry_ok = True
                            except Exception:
                                traceback.print_exc()
                        if not _checkpoint_retry_ok:
                            # Full mission restart as last resort. Preserve
                            # the checkpoint flag so the next death respawn
                            # uses the checkpoint instead of restarting the
                            # entire mission from the intro cutscene.
                            m2.start_mission2(preserve_timer=False)
                            if _checkpoint_was_reached:
                                STATE.mission2_checkpoint_reached = True
                    elif getattr(STATE, "active_mission", "MISSION1") == "MISSION3":
                        from missions import m3
                        # Deepest phase reached, mirroring
                        # restart_current_mission(): the Kill Order and the
                        # Broadcast Wing are the two gauntlets, so a respawn
                        # there beats dumping the player back in the atrium.
                        if getattr(STATE, "mission3_broadcast_checkpoint_reached", False):
                            m3.start_mission3_broadcast_checkpoint(preserve_timer=False)
                        elif getattr(STATE, "mission3_kill_order_checkpoint_reached", False):
                            m3.start_mission3_kill_order_checkpoint(preserve_timer=False)
                        elif getattr(STATE, "mission3_archives_checkpoint_reached", False):
                            m3.start_mission3_archives_checkpoint(preserve_timer=False)
                        elif getattr(STATE, "mission3_comms_checkpoint_reached", False):
                            m3.start_mission3_comms_checkpoint(preserve_timer=False)
                        elif getattr(STATE, "mission3_breakout_checkpoint_reached", False):
                            m3.start_mission3_breakout_checkpoint(preserve_timer=False)
                        else:
                            m3.start_mission3(preserve_timer=False)
                    else:
                        from missions import m1
                        m1.start_mission(preserve_timer=False)
                except Exception as _fallback_err:
                    traceback.print_exc()
                    trigger_transition("MENU")
                    menu.reset_death_animation()
                    return
            gsm.transition("GAME")
            pygame.mouse.set_visible(False)
            menu.reset_death_animation()
        elif menu.death_buttons[1].is_clicked(event, (mouse_x, mouse_y)):
            trigger_transition("MENU")
            menu.reset_death_animation()

    def update(self, dt):
        pass

    def set_ambience(self):
        _set_ambience({"heartbeat"})

    def render(self, surface):
        if (getattr(STATE, "active_mission", "MISSION1") == "MISSION3"
                and getattr(STATE, "m3_black_ledger_death_active", False)
                and hasattr(menu, "draw_black_ledger_death_buttons")):
            # Black Ledger death is its own final screen. Do NOT call
            # gc.game_draw() here: that draws the gameplay HUD, minimap,
            # objective, ammo panel, etc. The final animated ledger frame
            # becomes the death screen on a clean black-site background.
            surface.fill((3, 2, 2))
            try:
                from missions import m3
                m3._draw_black_ledger_death_overlay()
            except Exception:
                # If the custom renderer ever fails, fall back to the normal
                # death screen rather than trapping the player.
                gc.game_draw(STATE.camera_x, STATE.camera_y)
            menu.draw_black_ledger_death_buttons()
            return

        gc.game_draw(STATE.camera_x, STATE.camera_y)
        _g = _advance_grain()
        if _g is not None:
            surface.blit(_g, (0, 0))
        menu.draw_death_screen()


class _MissionCompleteState(GameState):
    name = "MISSION_COMPLETE"

    @staticmethod
    def _has_next_mission():
        active = getattr(gc, "active_mission", "MISSION1")
        if active == "MISSION1":
            return hasattr(gc, "mission2_intro_shots")
        nxt = {
            "MISSION2": "start_mission3",
            "MISSION3": "start_mission4",
            "MISSION4": "start_mission5",
            "MISSION5": "start_mission6",
            "MISSION6": "start_mission7",
            "MISSION7": "start_mission8",
        }.get(active)
        return bool(nxt and hasattr(gc, nxt))

    @staticmethod
    def _advance_campaign():
        active = getattr(gc, "active_mission", "MISSION1")
        if active == "MISSION1":
            gc.mission_start_time = _now_ms()
            gc.mission_end_time = 0
            start_cutscene(gc.mission2_intro_shots, "MISSION2", use_fades=False)
            trigger_transition("CUTSCENE")
        elif active == "MISSION2":
            gc.mission_start_time = _now_ms()
            gc.mission_end_time = 0
            gc.start_mission3(preserve_timer=True)
            start_cutscene(gc.mission3_intro_shots, "GAME", use_fades=True)
            trigger_transition("CUTSCENE")
            pygame.mouse.set_visible(True)
        elif active == "MISSION3":
            gc.mission_start_time = _now_ms()
            gc.mission_end_time = 0
            gc.start_mission4(preserve_timer=True)
            start_cutscene(gc.mission4_intro_shots, "MISSION4", use_fades=True)
            trigger_transition("CUTSCENE")
            pygame.mouse.set_visible(True)
        elif active == "MISSION4":
            gc.mission_start_time = _now_ms()
            gc.mission_end_time = 0
            gc.start_mission5(preserve_timer=True)
            start_cutscene(gc.mission5_intro_shots, "MISSION5", use_fades=True)
            trigger_transition("CUTSCENE")
            pygame.mouse.set_visible(True)
        elif active == "MISSION5" and hasattr(gc, "start_mission6"):
            gc.mission_start_time = _now_ms()
            gc.mission_end_time = 0
            gc.start_mission6(preserve_timer=True)
            _start_m6_cutscene(gc.mission6_intro_shots, "MISSION6")
            pygame.mouse.set_visible(True)
        elif active == "MISSION6" and hasattr(gc, "start_mission7"):
            gc.mission_start_time = _now_ms()
            gc.mission_end_time = 0
            gc.start_mission7(preserve_timer=True)
            trigger_transition("GAME")
            pygame.mouse.set_visible(False)
        elif active == "MISSION7" and hasattr(gc, "start_mission8"):
            gc.mission_start_time = _now_ms()
            gc.mission_end_time = 0
            gc.start_mission8(preserve_timer=True)
            trigger_transition("GAME")
            pygame.mouse.set_visible(False)
        else:
            trigger_transition("MENU")
            pygame.mouse.set_visible(True)

    def enter(self):
        global mission_complete_timer, mission_complete_fade
        mission_complete_timer = 0
        mission_complete_fade = 0
        if getattr(STATE, "mission_start_time", 0) and not getattr(STATE, "mission_end_time", 0):
            STATE.mission_end_time = _now_ms()
        try:
            from ui import mission_complete as _mc_ui
            _mc_ui.enter()
        except Exception:
            pass
        # Save exactly once on entry - before any handler can zero the timer.
        report = _mission_report_data(success=True)
        save_system.save_mission_complete_record(
            getattr(gc, "active_mission", "MISSION1"),
            report["time_str"],
            stats=report,
        )

    def exit(self):
        audio.fade_out_music(900)

    def handle_event(self, event, mouse_x, mouse_y, keys):
        from ui import mission_complete as _mc_ui
        action = _mc_ui.handle_event(
            event, mouse_x, mouse_y, STATE,
            mission_complete_timer, self._has_next_mission(),
        )
        if action == "continue":
            self._advance_campaign()
        elif action == "menu":
            trigger_transition("MENU")
            pygame.mouse.set_visible(True)

    def update(self, dt):
        pass

    def set_ambience(self):
        _set_ambience(set())
        if mission_complete_timer == 1:
            audio.play("mission_complete", volume=0.6)
        audio.play_music("assets/music/ost/19_paper_trail.mp3", volume=0.26, fade_ms=2200)

    def render(self, surface):
        global mission_complete_timer, mission_complete_fade
        mission_complete_timer += 1
        mission_complete_fade = min(255, mission_complete_timer * 5)
        from ui import mission_complete as _mc_ui
        report = _mission_report_data(success=True)
        _mc_ui.draw(
            surface, STATE, report, mission_complete_timer,
            _now_ms(), get_scaled_mouse(), self._has_next_mission(),
        )


# ═══════════════════════════════════════════════
# FSM REGISTRATION
# ═══════════════════════════════════════════════

for _state_cls in (
    _BootIntroState, _EngineIntroState,
    _MenuState, _SlotSelectState, _MultiplayerState, _SettingsState,
    _ShopState,
    _CutsceneState, _CreditsState, _BriefingState, _WalkState, _GameState_,
    _NotebookInspectState, _PausedState,
    _DeathState, _MissionCompleteState,
):
    gsm.add(_state_cls())

gsm.transition("BOOT_INTRO")
_apply_dev_args()

# ─────────────────────────────────────────────
# DEV TOOLS - Level Editor & Console
# ─────────────────────────────────────────────
level_editor = LevelEditor()
console = Console()

# RPE6 Phase 10 (§6.19): debug overlay / inspector / collision view.
from game.devtools import DEV as _devtools  # noqa: E402
_DEV_MODE = is_dev_mode()

console.bind("scene", lambda name: (gsm.transition(name.upper()), f"scene -> {name.upper()}")[1])
console.bind("events", lambda: _console_events_tail())
_dev_sim_ms = 0.0
_dev_draw_ms = 0.0


def _console_events_tail():
    try:
        bus = _rpe6_config._engine_app.events
        return [repr(e)[:70] for e in bus.tail(10)] or ["(no events yet)"]
    except Exception as e:
        return [f"events unavailable: {e!r}"]


def _console_timeline_play(timeline_id, t_ms=0):
    try:
        from game import timelines as _tl
        data = _tl.timeline(timeline_id)
        if data is None:
            return f"timeline {timeline_id!r} not found"
        shots = _tl.shots(timeline_id, [])
        start_cutscene(shots, "MENU")
        if active_cutscene is not None and t_ms:
            active_cutscene.start_time -= int(t_ms)
        return f"playing timeline {timeline_id} ({len(shots)} shots) from {t_ms}ms"
    except Exception as e:
        return f"timeline failed: {e!r}"


console.bind("timeline", _console_timeline_play)


def _console_heat(value):
    try:
        from missions.m5 import quarter as _q  # lazy: mission module (app-side binding, keeps core.console shared-clean)
        if value is not None:
            _q._S["heat"] = float(value)
        return f"m5 quarter heat={_q._S.get('heat')}"
    except Exception:
        return "heat: M5 quarter state not loaded"


def _console_reload():
    try:
        from game import levels as _lv, dialogues as _dl, timelines as _tl
        from art import m5 as _art
        _lv._cache.clear(); _dl._cache.clear(); _tl._cache.clear()
        _art.invalidate()
        return "reloaded: level/dialogue/timeline caches + m5 art"
    except Exception as e:
        return f"reload failed: {e!r}"


console.bind("heat", _console_heat)
console.bind("reload", _console_reload)


def _devtools_cutscene_info():
    cp = active_cutscene
    if cp is None or not cp.shots:
        return None
    shot = cp.current_shot or {}
    return {"idx": cp.shot_idx, "count": len(cp.shots),
            "scene": shot.get("scene", "?"), "speaker": shot.get("speaker", ""),
            "text": shot.get("text", "")}


_devtools.bind_cutscene(_devtools_cutscene_info)


def _console_skip_cutscene():
    cp = active_cutscene
    if cp is None or cp.completed:
        return "skip_cutscene: no cutscene playing"
    cp.skip_to_end = True
    return "skip_cutscene: ending the cutscene"


console.bind("skip_cutscene", _console_skip_cutscene)
_devtools.bind_skip(_console_skip_cutscene)


def _devtools_cache_line():
    from art import m5 as _m5art  # lazy: A-008 shim (same import as _rpe6_hot_reload)
    return f"assets registered={len(_m5art.registry().ids())}"

def _update_editor_map():
    mission = getattr(gc, "active_mission", "MISSION1")
    try:
        if mission == "MISSION1":
            from missions import m1
            level_editor.set_map(m1.mission1_map, map_name="mission1")
        elif mission == "MISSION2":
            from missions import m2
            level_editor.set_map(m2.MISSION2_MAP, map_name="mission2")
        elif mission == "MISSION3":
            from missions import m3
            level_editor.set_map(m3.MISSION3_MAP, map_name="mission3")
    except (ImportError, AttributeError):
        pass

# ─────────────────────────────────────────────
# Apply saved display mode on startup
# ─────────────────────────────────────────────
try:
    apply_display_mode(display_mode, menu.SETTINGS_RESOLUTIONS[res_idx])
except Exception as _e:
    print(f"Startup display apply failed (non-fatal): {_e}")


# ═══════════════════════════════════════════════
# MAIN LOOP - CLEAN FSM DISPATCH
# ═══════════════════════════════════════════════

MAX_DT = 0.05
running = True
import time as _loop_time
from core.frame_pacer import Pacer as _Pacer
from core import runtime_perf as _runtime_perf
from core import smoothing as _smoothing
from game import topdown3d as _loop_td
from ui.main import CURSOR_ARROW_STATES as _CURSOR_ARROW_STATES
from ui import hud as _loop_hud
try:
    from ui import upload_os as _loop_upload_os
except ImportError:
    _loop_upload_os = None
try:
    from game import perf_governor as _loop_pg
except Exception:
    _loop_pg = None
try:
    from engine3d import gles as _loop_gles
except Exception:
    _loop_gles = None
_pacer = _Pacer()
_smooth_hz = 0          # screen rate while the frame is blended, else 0
_frame_steps = 1        # game steps the last frame ran
try:
    from mobile import is_mobile as _boot_is_mob_p
    if _boot_is_mob_p():
        _pacer.set_target_fps(SETTINGS.mobile_fps_cap)
except Exception:
    pass
_last_gc_state = ""
_last_mouse_visible = None
try:
    from mobile import is_android as _boot_is_android
    if _boot_is_android():
        # Cap catch-up simulation ticks on Android at 3 (matches MAX_DT=0.05 s
        # = 3x 60 Hz ticks so gameplay stays 100% real-time down to 20 FPS
        # without ever feeling slow-motion or spiraling on load hitches).
        _rpe6_config_clock = getattr(getattr(config, "_engine_app", None), "clock", None)
        if _rpe6_config_clock is not None:
            _rpe6_config_clock.max_steps = 3
except Exception:
    pass


def _is_game_modal_ui_active() -> bool:
    """True when an interactive modal/minigame inside GAME wants direct touch taps."""
    if getattr(gc, "safe_keypad_active", False) or getattr(gc, "truck_hotwiring", False):
        return True
    if getattr(gc, "active_read_note", False):
        return True
    am = getattr(gc, "active_mission", "MISSION1")
    if am == "MISSION2" and getattr(gc, "mission2_card", None):
        return True
    if am in ("MISSION2", "MISSION3") and _loop_upload_os is not None:
        try:
            if _loop_upload_os.is_upload_os_active():
                return True
        except Exception:
            pass
    if am == "MISSION3":
        if getattr(gc, "mission3_stage", "") == "interrogation":
            return True
        try:
            from missions import m3 as _m3_mod
            if _m3_mod.is_crafting_active():
                return True
        except Exception:
            pass
    if am == "MISSION4" and getattr(STATE, "m4_dialogue_active", False):
        return True
    if am == "MISSION5":
        if getattr(STATE, "m5_dialogue_active", False):
            return True
        try:
            from missions import m5 as _m5_mod
            if _m5_mod.inspect_active():
                return True
        except Exception:
            pass
    if am == "MISSION0" and getattr(STATE, "m0_briefing_active", False):
        return True
    if am == "MISSION7" and (
        getattr(STATE, "m7_choice_active", False)
        or getattr(STATE, "m7_farm_dialogue_active", False)
    ):
        return True
    return False


def _is_game_shoot_locked() -> bool:
    """True when 2D auto-fire must not fire (standoffs, locked beats, peaceful stages)."""
    if getattr(STATE, "_m1_standoff", None):
        return True
    am = getattr(gc, "active_mission", "MISSION1")
    if am == "MISSION2" and getattr(gc, "blocks_player_actions", lambda: False)():
        return True
    if am == "MISSION0" and (
        getattr(STATE, "m0_briefing_active", False)
        or getattr(STATE, "m0_3d_active", False)
    ):
        return True
    if am == "MISSION7" and not getattr(STATE, "m7_raid_active", False):
        return True
    if am == "MISSION8" and not (
        getattr(STATE, "m8_trap_active", False)
        or getattr(STATE, "m8_kill_active", False)
        or getattr(STATE, "m8_chase_active", False)
        or getattr(STATE, "m8_mansion_active", False)
        or getattr(STATE, "m8_flight_active", False)
        or getattr(STATE, "m8_ridge_active", False)
    ):
        return True
    return False


def _smooth_play() -> bool:
    """True in plain top-down play, the scenes core.smoothing can blend. The rest stays at 60.

    Call once per frame: asks whether the top-down camera drew the last one
    (the yard, the train and the sniper share these missions but not that camera)."""
    drawn, _loop_td.FRAME["drawn"] = _loop_td.FRAME["drawn"], False
    return bool(drawn and SETTINGS.frame_rate_screen and gsm.current_name == "GAME" and not gsm.transitioning
                and not _fixedstep.is_enabled() and not _input_recorder.enabled()
                and os.environ.get("ACA_FREEZE", "") != "1" and os.environ.get("ACA_NO_INTERP", "") != "1"
                and STATE.player is not None
                and not getattr(STATE, "mission2_evidence_cinematic_active", False)
                and not _is_game_modal_ui_active())


# RPE6 ADAPTER A-002: the loop body is unchanged; it now runs as one frame
# of a scene hosted by engine.core.App.run_scene (crash reports on uncaught
# errors). Every name the body assigns stays a module global, exactly as
# under the old module-level `while running:` loop.
def _legacy_frame():
    global CURSOR_ARROW_STATES, _frame_ms, _hud, _mp_live, _s, _sim_step, current_name, dt, event, keys, mouse_visible, mouse_x, mouse_y, music_state, new_mode, running, upload_os
    global _dev_sim_ms, _dev_draw_ms, gsm_frame_count, _last_gc_state, _last_mouse_visible, _smooth_hz, _frame_steps
    _dev_t0 = _loop_time.perf_counter()
    _smooth = _smooth_play()
    if _smooth and not _smooth_hz:
        _smooth_hz = _smoothing.screen_hz()
    elif not _smooth:
        _smooth_hz = 0
        _smoothing.forget()
    _smooth = _smooth_hz > 0
    _pacer.set_screen_hz(_smooth_hz)
    dt = min(_pacer.wait(), MAX_DT)   # whole 1/60 s steps per frame (core.frame_pacer)
    _work_t0 = _loop_time.perf_counter()
    if _loop_pg is not None:
        try:
            _loop_pg.begin_frame()
        except Exception:
            pass
    _frame_ms = clock.tick()
    gsm_frame_count += 1
    _cut_watch()
    _devtools.frames.push(_frame_ms, _dev_sim_ms, _dev_draw_ms)   # RPE6 P10
    STATE.dt = dt
    mouse_x, mouse_y = get_scaled_mouse()
    keys = pygame.key.get_pressed()
    try:
        keys = _input_adapter.apply(keys)   # RPE6 P9: bindings + gamepad (identity at defaults)
    except Exception:
        pass

    if hasattr(audio, "update") and _frame_steps:   # its delays count 1/60 s steps
        audio.update()

    # ── Radio director: release queued transmissions (called in all states;
    # the pump itself decides whether the current state may speak) ──
    # Gated by interactions.radio_allowed(): only GAME / WALK outside
    # cutscene handoffs and dialogue; PAUSED/SETTINGS freeze the radio clock.
    interactions.pump_radio(gsm.current_name, gsm.transitioning)

    # ── Mouse visibility ──
    current_name = gsm.current_name
    # Hide the OS pointer wherever the game draws its own cursor instead:
    #   GAME / WALK          → combat reticle (drawn by the mission modules)
    #   menu-family states   → custom tactical arrow (ui.main.draw_menu_cursor)
    # Single source of truth for the menu half is ui.main.CURSOR_ARROW_STATES;
    # hiding the pointer on a state that draws no cursor would strand the user
    # with no visible pointer at all.
    CURSOR_ARROW_STATES = _CURSOR_ARROW_STATES
    mouse_visible = current_name not in (CURSOR_ARROW_STATES | {"GAME", "WALK", "CREDITS"})
    if current_name == "GAME":
        if level_editor.active:
            mouse_visible = True
        elif _loop_upload_os is not None and _loop_upload_os.is_upload_os_active():
            mouse_visible = False
    _mob_active = False
    _mob_overlay = None
    _mob_aa = None
    _mob_modal = False
    try:
        from mobile import aim_assist as _mob_aa_mod
        from mobile import is_mobile as _is_mobile, is_mobile_preview as _is_mob_prev
        from mobile import overlay as _get_mob_overlay
        if _is_mobile():
            _mob_active = True
            _mob_overlay = _get_mob_overlay()
            _mob_aa = _mob_aa_mod
            _mob_mp_live = (current_name == "MULTIPLAYER"
                            and not _match_screen.wants_menu_cursor())
            _mob_mp_defusal = bool(_mob_mp_live and _match_screen._is_defusal())
            _mob_modal = (
                (current_name == "GAME" and _is_game_modal_ui_active())
                or (current_name == "WALK" and bool(getattr(gc, "walk_dialogue_active", False)))
            )
            _mob_ctx = (
                _mob_aa.combat_context(current_name, mp_live=_mob_mp_live, mp_defusal=_mob_mp_defusal)
                if (not _mob_modal and current_name in ("GAME", "WALK", "MULTIPLAYER"))
                else None
            )
            _mob_overlay.set_state(
                current_name, mp_live=_mob_mp_live, modal_ui=_mob_modal, combat_ctx=_mob_ctx
            )
            if _is_mob_prev():
                mouse_visible = True
    except Exception:
        pass
    if mouse_visible != _last_mouse_visible:
        _last_mouse_visible = mouse_visible
        pygame.mouse.set_visible(mouse_visible)

    def _dispatch_one_event(ev):
        global running, new_mode, mouse_x, mouse_y
        # Refresh canvas pointer coordinates for every pointer event so taps
        # and drags always hit-test against the live touch/click position.
        if ev.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION):
            if _mob_active and _mob_overlay is not None:
                _pt = _mob_overlay.pointer_canvas()
                if _pt is not None:
                    mouse_x, mouse_y = _pt
                elif hasattr(ev, "pos"):
                    mouse_x, mouse_y = config.window_to_canvas(ev.pos[0], ev.pos[1])
            elif hasattr(ev, "pos"):
                mouse_x, mouse_y = config.window_to_canvas(ev.pos[0], ev.pos[1])

        if ev.type in (pygame.VIDEORESIZE, getattr(pygame, "WINDOWSIZECHANGED", -1),
                       getattr(pygame, "WINDOWRESIZED", -1)):
            config.reset_present_cache()

        # Global: mute on focus loss
        if ev.type == pygame.ACTIVEEVENT:
            try:
                from core.user_settings import SETTINGS as _s
                if _s.mute_on_focus_loss:
                    if ev.gain == 0:
                        audio.mute_all()
                    else:
                        audio.unmute_all()
            except Exception:
                pass

        # Global: F11 fullscreen toggle
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_F11:
            new_mode = 1 if display_mode == 0 else 0
            apply_display_mode(new_mode, menu.SETTINGS_RESOLUTIONS[res_idx])
            if gsm.current_name == "SETTINGS":
                _preview_settings()
            else:
                _persist_settings()
            return

        # F12 - Level Editor toggle (gameplay only, dev mode)
        if _DEV_MODE and ev.type == pygame.KEYDOWN and ev.key == pygame.K_F12:
            if gsm.current_name == "GAME":
                if level_editor.map_data is None:
                    _update_editor_map()
                level_editor.toggle()
            return

        # `~` - Developer Console toggle (any state, dev mode)
        if _DEV_MODE and ev.type == pygame.KEYDOWN and ev.key == pygame.K_BACKQUOTE:
            console.toggle()
            return

        # RPE6 P10: F3/F4 overlay toggles + inspector clicks (dev mode)
        if _DEV_MODE and _devtools.handle_event(
                ev, (mouse_x, mouse_y),
                "CONSOLE" if console.active else gsm.current_name):
            return

        # Console consumes all events while active
        if _DEV_MODE and console.active:
            console.handle_event(ev)
            return

        # Level Editor processes events alongside game
        if _DEV_MODE and level_editor.active:
            level_editor.handle_event(ev)

        # State-level event handling
        if not gsm.transitioning:
            gsm.current.handle_event(ev, mouse_x, mouse_y, keys)

    # ── Event dispatch ──
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False
            continue

        if _mob_active and _mob_overlay is not None:
            _consumed, _emitted = _mob_overlay.process_event(event, current_name)
            for _syn_ev in _emitted:
                _dispatch_one_event(_syn_ev)
            if _consumed:
                continue

        _dispatch_one_event(event)

    # ── Mobile twin-stick 2D aim assist & continuous fire stick ──
    if _mob_active and _mob_overlay is not None and _mob_aa is not None:
        if current_name in ("GAME", "WALK") and not _mob_modal and not gsm.transitioning:
            _mob_aa.compute_2d_aim(_mob_overlay, current_name)
            if (
                current_name == "GAME"
                and _mob_overlay.should_auto_fire_2d()
                and not _is_game_shoot_locked()
            ):
                gc.handle_shoot()
        elif current_name != "MULTIPLAYER":
            _mob_aa.clear_lock()

    # ── Update dispatch ──
    # NOTE: `keys` is read as a module-level global. It's set each frame
    # at the top of the loop. This works because Python's while-loop
    # doesn't create a new scope. If the loop is ever moved into a
    # function, `keys` must be passed as a parameter to update().
    #
    # ── Fixed-timestep (multiplayer only) ──
    # Off by default: single-player keeps the exact legacy variable-dt
    # behaviour, one update() call per rendered frame. When a multiplayer
    # session enables it (core.fixedstep.set_enabled(True)), the simulation
    # is instead advanced in whole 1/60 s ticks, so a frame counter like
    # `fire_cooldown -= 1` advances the same amount of *game time* on every
    # machine. Without this the host's hardware silently sets the rules of
    # the match: a host rendering at 30 FPS would hand out half the fire rate
    # of one at 60. Rendering is untouched and still happens once per frame,
    # so this cannot change how anything looks.
    #
    # Deliberate asymmetry: this loop advances the simulation and nothing
    # else. Audio, ambience, event handling and rendering stay per-frame so
    # they keep their real-time feel and the frame rate stays free of
    # simulation concerns.
    _frame_steps = 1
    if _fixedstep.is_enabled():
        for _sim_step in range(_fixedstep.clock().steps(dt)):
            # Each tick sees exactly one fixed dt, so `60.0 * STATE.dt` is
            # exactly 1.0 and px/frame speeds mean the intended thing.
            STATE.dt = _fixedstep.clock().dt
            if not gsm.transitioning:
                gsm.current.update(_fixedstep.clock().dt)
    else:
        # RPE6 Phase 1 (ADR-004): single-player now also runs on the engine's
        # fixed-step clock (App.clock, 60 Hz, max 5 steps/frame). Render,
        # audio and events stay per-frame, exactly like the MP branch above.
        _eng_clock = _rpe6_config._engine_app.clock
        _steps = _eng_clock.advance(dt)
        if _smooth:
            _frame_steps = _steps
        for _sim_step in range(_steps):
            if _smooth:
                _smoothing.remember()
            STATE.dt = _eng_clock.dt
            if not gsm.transitioning:
                gsm.current.update(_eng_clock.dt)
            _eng_clock.tick()

    # ── Ambience dispatch ──
    if not _GameState_._egg3d_live():
        gsm.current.set_ambience()

    # ── World ambience layers (zone-driven loops + scheduled foley) ──
    if _frame_steps and not _GameState_._egg3d_live():
        ambience.update_ambience()
    # Stream menu music on menu-family states
    music_state = gsm.next_state if gsm.transitioning and gsm.fade_speed > 0 else current_name
    _set_menu_music(music_state in MENU_MUSIC_STATES)
    # OST under quiet play and fights (M1-M6, prologue walk); M7 has its own cues
    score.update("EGG" if _GameState_._egg3d_live() else current_name, dt)

    _dev_sim_ms = (_loop_time.perf_counter() - _work_t0) * 1000.0   # RPE6 P10 sim split (unslept)
    # ── Render dispatch ──
    # A frame between two steps must not use up counters that the draw code ticks once per step.
    _held = None if _frame_steps else (STATE.muzzle_flash_timer, STATE.crosshair_kick)
    if _smooth:
        with _smoothing.blended(_rpe6_config._engine_app.clock.alpha):
            gsm.current.render(screen)
    else:
        gsm.current.render(screen)

    # ── Screen-space cursors (two call sites, mutually exclusive) ──
    # Both are drawn here, after the state's own pass, so they persist no
    # matter what the state rendered on top. Each owns its own state gate:
    #   hud.draw_crosshair()    → GAME / WALK (aiming)
    #   menu.draw_menu_cursor() → every menu-family screen (pointing)
    # They never both paint: the two state sets are disjoint by construction.
    _hud = _loop_hud
    if _mob_active and _mob_aa is not None and current_name in ("GAME", "WALK", "MULTIPLAYER") and not _mob_modal:
        _mob_aa.draw_lock_indicator(screen)
    # the state that was just drawn: an update may have hard-cut to a film
    _hud.draw_crosshair(screen, gsm.current_name)
    if _held is not None:
        STATE.muzzle_flash_timer, STATE.crosshair_kick = _held
    # MULTIPLAYER is a menu-family state, but a live arena match renders
    # through that state name and aims with the combat reticle. Keep the
    # arrow during play; keep it visible on the host's frozen waiting screen
    # so COPY CODE remains easy to target. The pause menu also needs the arrow
    # back to click RESUME / LEAVE MATCH.
    # MULTIPLAYER is the one menu-family state that also hosts live play, so it
    # decides for itself which pointer owns the frame. Asking the match screen
    # rather than testing its mode here keeps host and joiner on the same rule:
    # the frozen lobby and the start countdown want the arrow, a live round
    # wants the reticle. The previous inline test used waiting_for_player(),
    # which only ever returns True for the host -- so a joiner in the very same
    # lobby lost the arrow they needed to click the team panels with.
    _mp_live = (current_name == "MULTIPLAYER"
                and not _match_screen.wants_menu_cursor())
    menu.draw_menu_cursor(screen, current_name, suppressed=_mp_live)

    # ── Dev tool overlays ──
    if _DEV_MODE:
        level_editor.draw(screen)
        console.draw(screen)
        _devtools.draw(screen)   # RPE6 P10: F3 overlay / inspector / F4 collision

    # ── FSM transition overlay ──
    gsm.update_transition()
    gsm.draw_transition(screen)

    # ── Global post-processing ──
    _apply_postprocess()

    _pres_t0 = _loop_time.perf_counter()
    _present_frame()
    _flip_t0 = _loop_time.perf_counter()
    _work_ms = (_flip_t0 - _work_t0) * 1000.0
    _dev_draw_ms = (_flip_t0 - _work_t0) * 1000.0 - _dev_sim_ms   # RPE6 P10
    if _mob_active and _loop_gles is not None:
        _loop_gles.yield_to_display()
    pygame.display.flip()
    if _mob_active:
        try:
            from mobile import diagnostics as _loop_diag
            _loop_diag.record_frame(current_name, _frame_ms, _work_ms)
        except Exception:
            pass
    if _mob_active and _mob_overlay is not None and _mob_overlay.perf_hud_enabled():
        _after_flip = _loop_time.perf_counter()
        _mob_overlay.record_perf(
            _frame_ms,
            _dev_sim_ms,
            (_pres_t0 - _work_t0) * 1000.0 - _dev_sim_ms,
            (_flip_t0 - _pres_t0) * 1000.0,
            (_after_flip - _flip_t0) * 1000.0,
        )
    _hang_watch()
    # RPE6 B-001: the frame-coherent wall clock (engine.core.now_ms/now_s)
    # advances once per presented frame by the raw, unclamped frame time, so
    # every read during the next frame sees the same "now". Fed after flip:
    # reads during frame k return the time at which frame k-1 was presented.
    _rpe6_config._engine_app.clock.feed_wall(_frame_ms)
    if _loop_pg is not None:
        try:
            _pg_ms = _work_ms
            if _mob_active and _frame_ms > 21.0 and _work_ms > 11.0:
                _pg_ms = max(_work_ms, float(_frame_ms))
            _loop_pg.end_frame(current_name, dt_ms=_pg_ms)
        except Exception:
            pass
    if current_name != _last_gc_state:
        _last_gc_state = current_name
        _runtime_perf.gc_on_transition(current_name)
    else:
        _runtime_perf.gc_tick(current_name, _work_ms)
    if _RPE6_HOT_RELOAD is not None:          # dev only (ACARISTAN_HOT_RELOAD=1): poll every 500 ms
        _RPE6_HOT_RELOAD.poll(_now_ms())


from core import config as _rpe6_config  # noqa: E402
from core.scene_mirror import FsmSceneMirror as _FsmSceneMirror  # noqa: E402
from engine.scene import CutsceneScene as _RpeCutsceneScene, InspectScene as _RpeInspectScene, SceneStack as _RpeSceneStack  # noqa: E402,E501
from missions.m5 import inspect_fpv as _m5_inspect_fpv  # noqa: E402  (A-007 observer; M5-only inspect)
from engine.text import T as _T  # RPE6 Phase 4 text table

# FSM states that draw over the one below them (push/pop on the scene stack);
# every other state replaces the top. Data for the A-005 mirror, not game logic.
_RPE6_OVERLAY_STATES = frozenset({"PAUSED", "NOTEBOOK_INSPECT"})


def _rpe6_hot_reload():
    """RPE6 Phase 3 (§6.5 hot reload): ``ACARISTAN_HOT_RELOAD=1`` watches the sprite-pack
    sources + baked files; an edit re-executes the module, drops its cached surfaces and
    emits ``AssetReloaded`` on the engine bus (logged on the 'assets' channel). Off by default."""
    import os as _os
    if _os.environ.get("ACARISTAN_HOT_RELOAD", "0").strip() != "1":
        return None
    from art import m5 as _m5art
    from engine.assets import AssetWatcher as _AssetWatcher
    _reg = _m5art.registry()
    _reg.bus = _rpe6_config._engine_app.events
    _reg.log = _rpe6_config._engine_app.log
    _w = _AssetWatcher(_reg, interval_ms=500)
    _rpe6_config._engine_app.log.info("assets", "hot reload on: watching %d files" % _w.rescan())
    return _w


_RPE6_HOT_RELOAD = _rpe6_hot_reload()


class _LegacyGameScene:
    """RPE6 ADAPTER A-002: the whole legacy game as one engine scene.

    Owns the engine SceneStack that mirrors ``gsm`` (A-005, ``core.scene_mirror``):
    every FSM transition becomes push/pop/replace on the stack, so the scene
    trace (``log.channel("scene")``, ``stack.trace``) exists before any state is
    migrated. The stack never drives behaviour here.
    """

    def __init__(self):
        app = _rpe6_config._engine_app
        self.stack = _RpeSceneStack(ctx=app, log=app.log)
        _devtools.bind(scene_stack=self.stack.names, state_name=lambda: gsm.current_name,   # RPE6 P10
                       cache=_devtools_cache_line)
        self.mirror = _FsmSceneMirror(gsm, self.stack, _RPE6_OVERLAY_STATES, scene_factory=self._scene_for)
        _m5_inspect_fpv.on_change = self._on_inspect   # A-007: inspect_fpv -> InspectScene overlay

    @staticmethod
    def _scene_for(name, overlay):
        """A-007: the CUTSCENE state is mirrored as a CutsceneScene carrying the take that
        plays (shot list identity: first scene id + shot count). Timing stays with the
        legacy CutscenePlayer until the state is lifted (Phase 4); the scene is a mirror."""
        if name == "CUTSCENE" and active_cutscene is not None and active_cutscene.shots:
            shots = active_cutscene.shots
            take = f"{shots[0].get('scene', '?')}+{len(shots)}"
            return _RpeCutsceneScene(take, shots, renderer=None)
        return None

    def _on_inspect(self, is_active, key):
        stack = self.stack
        if is_active:
            if stack.top is None or stack.top.name != f"INSPECT[{key}]":
                scene = _RpeInspectScene(_m5_inspect_fpv, key)
                scene.started = True            # the module already started itself
                stack.push(scene)
        elif stack.top is not None and stack.top.name == f"INSPECT[{key}]":
            stack.pop()

    @property
    def done(self):
        return not running

    def frame(self):
        _legacy_frame()


_runtime_perf.tune_os_scheduling()
_runtime_perf.freeze_and_tune_gc()
_rpe6_config._engine_app.run_scene(_LegacyGameScene())
_runtime_perf.restore_runtime()
_hang_watch_close()

try:
    audio.hard_stop(music=True)          # no VO/loop tail after the window closes
    pygame.mixer.quit()
except Exception:
    pass
pygame.quit()
sys.exit()
