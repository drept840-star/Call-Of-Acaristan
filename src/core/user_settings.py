"""Live user settings - shared across all gameplay modules.

acaristan.py owns the authoritative variables (loaded from settings_store) and
pushes them into this module via push_from_raw() whenever a setting changes.
Gameplay code reads SETTINGS.* so we don't have to thread 18 parameters
through every function.

Keep this module dependency-free (no pygame, no state) so it imports cleanly
from anywhere.
"""


COLORBLIND_LABELS = ("off", "protanopia", "deuteranopia", "tritanopia")


class _Settings:
    def __init__(self):
        # ── Display ──
        self.fullscreen = False
        self.frame_rate_screen = False # draw at the screen's rate in top-down play
        self.mobile_fill_mode = 0      # 0=WIDE, 1=FULL, 2=FIT (mobile only)
        self.mobile_perf_hud = False   # compact FPS/phase timing strip on mobile
        self.mobile_quality = 0        # 0=AUTO, 1=LOW, 2=MEDIUM, 3=HIGH (mobile only)
        self.mobile_res_scale = 100    # 50..100 percent internal 3D resolution scale
        self.mobile_fps_cap = 60       # 60 or 30 FPS cap (mobile only)
        self.mobile_perf_mode = False  # opt-in 2.5D -> 2D fallback on slow top-down scenes
        self.brightness = 1.0          # 0.5 .. 1.5 multiplier (50 => 1.0 neutral)
        self.scanlines = True
        self.film_grain = True
        self.reduced_motion = False
        self.colorblind_mode = "off"
        # RPE6 P9 accessibility (live): shake 0..1 multiplier, flash cap, typewriter rate
        self.shake_scale = 1.0
        self.flash_reduction = False
        self.quality_3d = 2            # 0=off, 1=low, 2=high, 3=ultra (P11 + Pillar 5)
        self.gfx_volumetrics = True
        self.gfx_ssr = True
        self.gfx_aa = True
        self.gfx_shadows = True
        self.gfx_camera_fx = True
        self.text_speed_mul = 1.0

        # ── Audio ──
        self.master_volume = 1.0       # 0..1
        self.music_volume = 0.7
        self.sfx_volume = 0.85
        self.voice_volume = 0.85       # 0 = captions-only (no VO playback/ducking)
        self.subtitles = True
        self.subtitle_lang = "en"      # "en" | "ro" (subtitles, dialogue, radio, objectives)
        self.mute_on_focus_loss = True

        # ── Gameplay ──
        self.mouse_sensitivity = 1.0   # 0.25 .. 2.0
        self.invert_mouse_y = False
        self.aim_assist = False
        self.auto_reload = True
        self.particle_density = 1.0    # 0.0 .. 1.5

        # ── HUD ──
        self.show_crosshair = True
        self.crosshair_size = 6        # 3=small 6=medium 10=large (pixel half-extent)
        # NOTE: the reticle is an aiming aid and is only drawn in GAME / WALK.
        # Menu screens use the custom arrow cursor (ui.main.draw_menu_cursor)
        # instead, so there is deliberately no "crosshair in menus" option.

    def push_from_raw(self, raw: dict):
        """Update from the raw settings_store dict (0-100 ints, ints for modes).

        This is the single conversion point. acaristan.py calls this every time
        any setting changes; gameplay reads the already-converted float values.
        """
        if "display_mode" in raw:
            self.fullscreen = bool(raw["display_mode"])
        if "frame_rate_screen" in raw:
            self.frame_rate_screen = bool(raw["frame_rate_screen"])
        if "mobile_fill_mode" in raw:
            self.mobile_fill_mode = max(0, min(2, int(raw["mobile_fill_mode"])))
        if "mobile_perf_hud" in raw:
            self.mobile_perf_hud = bool(raw["mobile_perf_hud"])
        if "mobile_quality" in raw:
            self.mobile_quality = max(0, min(3, int(raw["mobile_quality"])))
        if "mobile_res_scale" in raw:
            self.mobile_res_scale = max(50, min(100, int(raw["mobile_res_scale"])))
        if "mobile_fps_cap" in raw:
            self.mobile_fps_cap = 30 if int(raw["mobile_fps_cap"]) <= 30 else 60
        if "mobile_perf_mode" in raw:
            self.mobile_perf_mode = bool(raw["mobile_perf_mode"])
        if "brightness" in raw:
            # 0..100 with 50 = neutral; map to 0.5 .. 1.5
            self.brightness = 0.5 + (raw["brightness"] / 100.0)
        if "scanlines" in raw:
            self.scanlines = bool(raw["scanlines"])
        if "grain" in raw:
            self.film_grain = bool(raw["grain"])
        if "reduced_motion" in raw:
            self.reduced_motion = bool(raw["reduced_motion"])
        if "shake_scale" in raw:
            self.shake_scale = max(0.0, min(1.0, raw["shake_scale"] / 100.0))
        if "quality_3d" in raw:
            self.quality_3d = int(raw["quality_3d"])
        if "gfx_volumetrics" in raw:
            self.gfx_volumetrics = bool(raw["gfx_volumetrics"])
        if "gfx_ssr" in raw:
            self.gfx_ssr = bool(raw["gfx_ssr"])
        if "gfx_aa" in raw:
            self.gfx_aa = bool(raw["gfx_aa"])
        if "gfx_shadows" in raw:
            self.gfx_shadows = bool(raw["gfx_shadows"])
        if "gfx_camera_fx" in raw:
            self.gfx_camera_fx = bool(raw["gfx_camera_fx"])
        if "flash_reduction" in raw:
            self.flash_reduction = bool(raw["flash_reduction"])
        if "text_speed" in raw:
            self.text_speed_mul = {0: 0.5, 1: 1.0, 2: 2.0}.get(int(raw["text_speed"]), 1.0)
        if "colorblind_mode" in raw:
            idx = int(raw["colorblind_mode"])
            if 0 <= idx < len(COLORBLIND_LABELS):
                self.colorblind_mode = COLORBLIND_LABELS[idx]

        if "master_volume" in raw:
            self.master_volume = raw["master_volume"] / 100.0
        if "music_volume" in raw:
            self.music_volume = raw["music_volume"] / 100.0
        if "sfx_volume" in raw:
            self.sfx_volume = raw["sfx_volume"] / 100.0
        if "voice_volume" in raw:
            self.voice_volume = max(0.0, min(1.0, raw["voice_volume"] / 100.0))
        if "subtitles" in raw:
            self.subtitles = bool(raw["subtitles"])
        if "subtitle_lang" in raw:
            self.subtitle_lang = "ro" if str(raw["subtitle_lang"]).strip().lower() == "ro" else "en"
        if "mute_on_focus_loss" in raw:
            self.mute_on_focus_loss = bool(raw["mute_on_focus_loss"])

        if "mouse_sensitivity" in raw:
            # 0..100 with 50 = 1.0; map to 0.25 .. 2.0 roughly linear
            self.mouse_sensitivity = max(0.25, raw["mouse_sensitivity"] / 50.0)
        if "invert_mouse" in raw:
            self.invert_mouse_y = bool(raw["invert_mouse"])
        if "aim_assist" in raw:
            self.aim_assist = bool(raw["aim_assist"])
        if "auto_reload" in raw:
            self.auto_reload = bool(raw["auto_reload"])
        if "particle_density" in raw:
            # 0..100 -> 0.0 .. 1.5 (100 = 1.5x denser than baseline)
            self.particle_density = (raw["particle_density"] / 100.0) * 1.5

        if "crosshair" in raw:
            self.show_crosshair = bool(raw["crosshair"])
        if "crosshair_size" in raw:
            self.crosshair_size = int(raw["crosshair_size"])


SETTINGS = _Settings()
