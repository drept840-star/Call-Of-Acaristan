"""On-screen Android touch controls (real multi-touch + PC mouse preview).

Draws directly onto the physical/logical display surface *after*
``core.config.present()`` blits the 1000x700 canvas. All button and joystick
graphics are pre-rendered once per layout into compact ``.convert_alpha()``
sprites (no per-frame full-screen ``SRCALPHA`` layer and no per-frame font
rendering), keeping overlay draw cost well under 0.5 ms on ARM64 phones.

Authoritative touch pipeline on Android (with ``SDL_TOUCH_MOUSE_EVENTS=0``):
- Held movement/action buttons -> ``forced_keys()`` merged by ``game.input_adapter``.
- Held ``FIRE`` / ``ADS`` buttons -> ``held_mouse_buttons()`` merged by
  ``core.config.get_mouse_pressed()`` so automatic weapons and ADS hold reliably.
- Menu / cinematic / modal-UI taps and drags -> update ``pointer_canvas()``
  immediately and return same-frame synthetic ``MOUSE*`` events via
  ``process_event()`` so first taps never miss against stale mouse coordinates
  and Settings sliders drag smoothly.
- Right-side drag (and drag while holding ``FIRE``) -> emits synthetic
  ``MOUSEMOTION.rel`` for 3D camera look and updates ``pointer_canvas()`` for
  2D/2.5D aiming.
"""
from __future__ import annotations

import math
import os
import time
from dataclasses import dataclass, field

import pygame

from .platform import is_android

# States that show the full twin-stick combat overlay.
_COMBAT_STATES = frozenset({"GAME", "WALK"})
# States that show compact skip/advance controls.
_CINE_STATES = frozenset({"CUTSCENE", "BRIEFING"})

# Android hardware Back button keycode in SDL2/pygame.
_K_AC_BACK = getattr(pygame, "K_AC_BACK", 1073742094)
_EV_BG = getattr(pygame, "APP_WILLENTERBACKGROUND", -1)
_EV_FOCUS_LOST = getattr(pygame, "WINDOWFOCUSLOST", -1)
_EV_WIN_SIZE = getattr(pygame, "WINDOWSIZECHANGED", -1)
_EV_WIN_RESIZED = getattr(pygame, "WINDOWRESIZED", -1)

# ZARYA-86 warm charcoal / amber / terminal-green palette.
_COL_RING_BG = (16, 20, 18, 138)
_COL_RING_BORDER = (186, 166, 122, 185)
_COL_RING_ACTIVE = (245, 190, 88, 232)
_COL_KNOB_IDLE = (212, 204, 184, 182)
_COL_KNOB_ACTIVE = (255, 204, 96, 238)
_COL_FIRE_BG = (132, 36, 30, 175)
_COL_FIRE_ACTIVE = (228, 76, 58, 235)
_COL_USE_PULSE_BG = (138, 96, 28, 215)
_COL_USE_PULSE_BORDER = (255, 212, 98, 245)
_COL_ADS_ON_BG = (118, 86, 30, 215)
_COL_BTN_HOT_BG = (52, 62, 52, 210)
_COL_TEXT = (242, 238, 226)
_COL_TEXT_SHADOW = (10, 12, 11)
_COL_BADGE_BG = (12, 16, 14, 180)
_COL_BADGE_FG = (88, 240, 162)

# Generous touch hitbox multiplier (visual radius * 1.18) for reliable thumb taps.
_HIT_SLOP = 1.18


def _opt_alpha(surf: pygame.Surface) -> pygame.Surface:
    try:
        return surf.convert_alpha()
    except Exception:
        return surf


def _load_overlay_font(px: int) -> pygame.font.Font:
    """Load the bundled pixel mono face cleanly (fallback to SysFont/default)."""
    px = max(10, int(px))
    try:
        from core.config import resource_path
        from engine.text import load_face

        font_dir = os.path.join(resource_path("assets"), "fonts")
        for name in ("DepartureMono-Regular.otf", "IBMPlexMono-Bold.ttf", "IBMPlexMono-SemiBold.ttf"):
            path = os.path.join(font_dir, name)
            if os.path.isfile(path):
                return load_face(path, px, "Consolas", True)
    except Exception:
        pass
    try:
        return pygame.font.SysFont("Consolas", px, bold=True)
    except Exception:
        return pygame.font.Font(None, px)


def _render_button_sprite(
    radius: int,
    label: str,
    bg: tuple[int, int, int, int],
    border: tuple[int, int, int, int],
    font: pygame.font.Font | None,
) -> pygame.Surface:
    pad = 4
    side = radius * 2 + pad * 2
    cx = cy = radius + pad
    surf = pygame.Surface((side, side), pygame.SRCALPHA)
    # Soft outer dark rim for contrast against bright playfield pixels.
    pygame.draw.circle(surf, (0, 0, 0, 96), (cx, cy), radius + 2)
    pygame.draw.circle(surf, bg, (cx, cy), radius)
    pygame.draw.circle(surf, border, (cx, cy), radius, 2)
    if radius >= 22:
        inner_border = (border[0], border[1], border[2], max(40, border[3] // 3))
        pygame.draw.circle(surf, inner_border, (cx, cy), radius - 4, 1)
    if font is not None and label:
        sh = font.render(label, False, _COL_TEXT_SHADOW)
        lbl = font.render(label, False, _COL_TEXT)
        tx = cx - lbl.get_width() // 2
        ty = cy - lbl.get_height() // 2
        surf.blit(sh, (tx + 1, ty + 1))
        surf.blit(lbl, (tx, ty))
    return _opt_alpha(surf)


def _render_stick_sprites(radius: int) -> tuple[pygame.Surface, pygame.Surface, pygame.Surface, pygame.Surface]:
    pad = 4
    side = radius * 2 + pad * 2
    cx = cy = radius + pad
    rings = []
    for border in (_COL_RING_BORDER, _COL_RING_ACTIVE):
        s = pygame.Surface((side, side), pygame.SRCALPHA)
        pygame.draw.circle(s, (0, 0, 0, 90), (cx, cy), radius + 2)
        pygame.draw.circle(s, _COL_RING_BG, (cx, cy), radius)
        pygame.draw.circle(s, border, (cx, cy), radius, 2)
        # Subtle cardinal tick marks inside the movement ring.
        tick_col = (border[0], border[1], border[2], max(55, border[3] // 2))
        t_in, t_out = max(6, radius - 10), max(8, radius - 3)
        pygame.draw.line(s, tick_col, (cx, cy - t_out), (cx, cy - t_in), 2)
        pygame.draw.line(s, tick_col, (cx, cy + t_in), (cx, cy + t_out), 2)
        pygame.draw.line(s, tick_col, (cx - t_out, cy), (cx - t_in, cy), 2)
        pygame.draw.line(s, tick_col, (cx + t_in, cy), (cx + t_out, cy), 2)
        rings.append(_opt_alpha(s))

    kr = max(14, int(radius * 0.36))
    kside = kr * 2 + pad * 2
    kcx = kcy = kr + pad
    knobs = []
    for col in (_COL_KNOB_IDLE, _COL_KNOB_ACTIVE):
        s = pygame.Surface((kside, kside), pygame.SRCALPHA)
        pygame.draw.circle(s, (0, 0, 0, 110), (kcx, kcy + 1), kr + 1)
        pygame.draw.circle(s, col, (kcx, kcy), kr)
        pygame.draw.circle(s, (255, 250, 236, 120), (kcx, kcy), max(4, kr - 3), 1)
        knobs.append(_opt_alpha(s))

    return (rings[0], rings[1], knobs[0], knobs[1])


def _render_fire_stick_sprites(radius: int, font: pygame.font.Font | None) -> tuple[pygame.Surface, pygame.Surface, pygame.Surface]:
    """Pre-render 2D twin-stick fire ring (idle + active) and sliding red trigger knob."""
    pad = 4
    side = radius * 2 + pad * 2
    cx = cy = radius + pad
    rings = []
    for bg, border in ((_COL_RING_BG, _COL_RING_BORDER), ((88, 26, 22, 165), _COL_FIRE_ACTIVE)):
        s = pygame.Surface((side, side), pygame.SRCALPHA)
        pygame.draw.circle(s, (0, 0, 0, 96), (cx, cy), radius + 2)
        pygame.draw.circle(s, bg, (cx, cy), radius)
        pygame.draw.circle(s, border, (cx, cy), radius, 2)
        t_in, t_out = max(6, radius - 9), max(8, radius - 3)
        tick_col = (border[0], border[1], border[2], max(70, border[3] // 2))
        pygame.draw.line(s, tick_col, (cx, cy - t_out), (cx, cy - t_in), 2)
        pygame.draw.line(s, tick_col, (cx, cy + t_in), (cx, cy + t_out), 2)
        pygame.draw.line(s, tick_col, (cx - t_out, cy), (cx - t_in, cy), 2)
        pygame.draw.line(s, tick_col, (cx + t_in, cy), (cx + t_out, cy), 2)
        rings.append(_opt_alpha(s))

    kr = max(18, int(radius * 0.46))
    kside = kr * 2 + pad * 2
    kcx = kcy = kr + pad
    knob = pygame.Surface((kside, kside), pygame.SRCALPHA)
    pygame.draw.circle(knob, (0, 0, 0, 120), (kcx, kcy + 1), kr + 2)
    pygame.draw.circle(knob, _COL_FIRE_ACTIVE, (kcx, kcy), kr)
    pygame.draw.circle(knob, (255, 212, 148, 215), (kcx, kcy), kr, 2)
    if font is not None:
        sh = font.render("FIRE", False, _COL_TEXT_SHADOW)
        lbl = font.render("FIRE", False, _COL_TEXT)
        tx = kcx - lbl.get_width() // 2
        ty = kcy - lbl.get_height() // 2
        knob.blit(sh, (tx + 1, ty + 1))
        knob.blit(lbl, (tx, ty))
    return (rings[0], rings[1], _opt_alpha(knob))


@dataclass
class _TouchButton:
    id: str
    label: str
    cx: float
    cy: float
    radius: float
    key: int | None = None
    mouse_button: int | None = None
    tap_only: bool = False
    toggle_ads: bool = False
    toggle_key: bool = False
    accent: str = "default"
    pressed_by: int | None = None
    surf_idle: pygame.Surface | None = field(default=None, repr=False)
    surf_hot: pygame.Surface | None = field(default=None, repr=False)
    surf_pulse: pygame.Surface | None = field(default=None, repr=False)

    def contains(self, x: float, y: float) -> bool:
        dx = x - self.cx
        dy = y - self.cy
        r = self.radius * _HIT_SLOP
        return (dx * dx + dy * dy) <= (r * r)


class TouchOverlay:
    """State-aware virtual gamepad/touch overlay for Android & Mobile Preview."""

    def __init__(self) -> None:
        self._state: str = "MENU"
        self._mp_live: bool = False
        self._modal_ui: bool = False
        self._is_3d: bool = False
        self._has_molotov: bool = False
        self._has_brick: bool = False
        self._can_swap_wep: bool = True
        self._near_interact: bool = False
        self._is_walk: bool = False
        self._scene_mode: str = ""
        self._ads_toggled: bool = False
        self._crouch_toggled: bool = False

        self._layout_size: tuple[int, int] = (0, 0)
        self._layout_mode: str = ""
        self._layout_sig: tuple = ()

        # Left movement stick geometry (in display surface pixels).
        self._stick_cx: float = 0.0
        self._stick_cy: float = 0.0
        self._stick_anchor_cx: float = 0.0
        self._stick_anchor_cy: float = 0.0
        self._stick_r: float = 64.0
        self._stick_finger: int | None = None
        self._stick_dx: float = 0.0  # -1..1
        self._stick_dy: float = 0.0  # -1..1
        self._stick_prev_dir_x: int = 0

        # Right 2D Twin-Stick FIRE Stick state (dynamically anchored to thumb-down
        # so off-center taps NEVER emit a bogus manual direction away from lock).
        self._fire_anchor_xy: tuple[float, float] | None = None
        self._fire_stick_dx: float = 0.0
        self._fire_stick_dy: float = 0.0
        self._fire_stick_max_mag: float = 0.0
        self._fire_pressed_at: float = 0.0
        self._fire_tap_snap: bool = False
        self._fire_stick_surfs: tuple[pygame.Surface, pygame.Surface, pygame.Surface] | None = None

        # Right-side aim / 3D camera look drag, plus drag-to-aim while firing.
        self._aim_finger: int | None = None
        self._aim_anchor_xy: tuple[float, float] | None = None
        self._aim_last_xy: tuple[float, float] | None = None
        self._fire_drag_last: tuple[float, float] | None = None
        self._look_sens: float = 1.20

        # Direct UI tap / slider drag finger (menu, cine, modal minigames).
        self._ui_finger: int | None = None
        self._ui_last_xy: tuple[float, float] | None = None

        # Authoritative live pointer position in 1000x700 canvas coordinates.
        self._pointer_canvas: tuple[int, int] | None = None

        self._buttons: list[_TouchButton] = []
        self._stick_surfs: tuple[pygame.Surface, ...] | None = None
        self._badge_surf: pygame.Surface | None = None
        self._font_label: pygame.font.Font | None = None
        self._font_small: pygame.font.Font | None = None
        self._font_unit: int = 0

        # Optional lightweight mobile performance HUD state.
        self._perf_font: pygame.font.Font | None = None
        self._perf_surf: pygame.Surface | None = None
        self._perf_last_render: float = 0.0
        self._perf_ema: dict[str, float] = {
            "fps": 60.0,
            "sim": 0.0,
            "draw": 0.0,
            "pres": 0.0,
            "flip": 0.0,
        }
        self._perf_win: list[float] = []
        self._perf_min_fps: float = 60.0
        # Two-frame ring of display-surface rects drawn by the overlay so
        # core.config.present() only repaints touched side-rail regions.
        self._dirty_prev: list[pygame.Rect] = []
        self._dirty_prev2: list[pygame.Rect] = []

    # ── State sync ────────────────────────────────────────────────────────
    def set_state(
        self,
        state_name: str,
        *,
        mp_live: bool = False,
        modal_ui: bool = False,
        combat_ctx: dict | None = None,
    ) -> None:
        prev_3d = self._is_3d
        prev_scene = self._scene_mode
        if combat_ctx is not None:
            self._is_3d = bool(combat_ctx.get("is_3d", False))
            self._has_molotov = bool(combat_ctx.get("has_molotov", False))
            self._has_brick = bool(combat_ctx.get("has_brick", False))
            self._can_swap_wep = bool(combat_ctx.get("can_swap_wep", True))
            self._near_interact = bool(combat_ctx.get("near_interact", False))
            self._is_walk = bool(combat_ctx.get("is_walk", False))
            self._scene_mode = str(combat_ctx.get("scene_mode", "") or "")
        elif state_name == "WALK":
            self._is_3d = False
            self._is_walk = True
            self._scene_mode = "walk"
        elif mp_live:
            self._is_3d = True
            self._is_walk = False
            self._scene_mode = "mp"
        elif modal_ui or state_name not in _COMBAT_STATES:
            self._scene_mode = ""

        if (
            state_name != self._state
            or mp_live != self._mp_live
            or modal_ui != self._modal_ui
            or prev_3d != self._is_3d
            or prev_scene != self._scene_mode
        ):
            self._state = state_name
            self._mp_live = mp_live
            self._modal_ui = modal_ui
            # Release held touches & ADS toggle cleanly across state transitions.
            for ev in self._release_all():
                try:
                    pygame.event.post(ev)
                except Exception:
                    pass

    def _mode(self) -> str:
        if self._modal_ui:
            return "menu"
        if self._state in _COMBAT_STATES or (self._state == "MULTIPLAYER" and self._mp_live):
            return "combat"
        if self._state in _CINE_STATES:
            return "cine"
        return "menu"

    def _has_move_stick(self) -> bool:
        return (
            self._mode() == "combat"
            and self._scene_mode not in ("m8_flight", "m8_ridge", "m8_kill", "beat", "cine_hold")
        )

    def _release_all(self) -> list[pygame.event.Event]:
        emitted: list[pygame.event.Event] = []
        if self._ads_toggled:
            self._ads_toggled = False
            pos = self._canvas_aim_in_window()
            emitted.append(pygame.event.Event(
                pygame.MOUSEBUTTONUP,
                pos=(int(pos[0]), int(pos[1])),
                button=3,
                synthetic=True,
            ))
        if self._crouch_toggled:
            self._crouch_toggled = False
            emitted.append(pygame.event.Event(
                pygame.KEYUP, key=pygame.K_c, mod=0, synthetic=True
            ))
        for btn in self._buttons:
            if btn.pressed_by is not None:
                if not btn.toggle_ads and not btn.toggle_key:
                    ev = self._make_release_event(btn)
                    if ev is not None:
                        emitted.append(ev)
                btn.pressed_by = None
        if self._ui_finger is not None:
            pos = self._ui_last_xy or self._canvas_aim_in_window()
            emitted.append(pygame.event.Event(
                pygame.MOUSEBUTTONUP,
                pos=(int(pos[0]), int(pos[1])),
                button=1,
                synthetic=True,
            ))
            self._ui_finger = None
            self._ui_last_xy = None
        self._stick_finger = None
        self._stick_dx = 0.0
        self._stick_dy = 0.0
        self._stick_prev_dir_x = 0
        self._stick_anchor_cx = self._stick_cx
        self._stick_anchor_cy = self._stick_cy
        self._fire_anchor_xy = None
        self._fire_stick_dx = 0.0
        self._fire_stick_dy = 0.0
        self._fire_stick_max_mag = 0.0
        self._fire_pressed_at = 0.0
        self._fire_tap_snap = False
        self._aim_finger = None
        self._aim_anchor_xy = None
        self._aim_last_xy = None
        self._fire_drag_last = None
        return emitted

    # ── Layout & pre-rendered sprite cache ────────────────────────────────
    def _ensure_layout(self, dw: int, dh: int) -> None:
        mode = self._mode()
        sig = (
            (
                self._is_3d,
                self._has_molotov,
                self._has_brick,
                self._can_swap_wep,
                self._is_walk,
                self._scene_mode,
            )
            if mode == "combat" else (self._state, self._modal_ui)
        )
        if (dw, dh) == self._layout_size and mode == self._layout_mode and sig == self._layout_sig:
            return
        self._layout_size = (dw, dh)
        self._layout_mode = mode
        self._layout_sig = sig
        self._buttons = []
        self._fire_stick_surfs = None

        unit = max(14.0, min(dw, dh) / 14.0)
        pad = unit * 0.55

        font_px = max(12, min(26, int(round(unit * 0.34))))
        if self._font_label is None or self._font_unit != font_px:
            self._font_unit = font_px
            self._font_label = _load_overlay_font(font_px)
            self._font_small = _load_overlay_font(max(10, int(round(unit * 0.24))))
            self._badge_surf = None

        if mode == "combat":
            self._stick_r = unit * 1.65
            self._stick_cx = pad + self._stick_r + unit * 0.32
            self._stick_cy = dh - pad - self._stick_r - unit * 0.24
            self._stick_anchor_cx = self._stick_cx
            self._stick_anchor_cy = self._stick_cy

            sub_r = unit * 0.74
            pause_btn = _TouchButton(
                "pause", "II", dw - pad - sub_r * 0.85,
                pad + sub_r * 0.85, sub_r * 0.78,
                key=pygame.K_ESCAPE, tap_only=True,
            )

            sm = self._scene_mode
            if sm == "cine_hold":
                # M2 3D sniper film: hold SKIP (K_SPACE) to skip, II to pause/exit.
                act_r = unit * 0.96
                self._buttons = [
                    _TouchButton("skip_hold", "SKIP", dw - pad - act_r - unit * 0.35,
                                 dh - pad - act_r - unit * 0.25, act_r,
                                 key=pygame.K_SPACE),
                    pause_btn,
                ]
            elif sm == "beat":
                # Story beat plates (M8 Revenge beats / M7 fallback): NEXT + Pause.
                act_r = unit * 0.96
                self._buttons = [
                    _TouchButton("next", "NEXT", dw - pad - act_r - unit * 0.35,
                                 dh - pad - act_r - unit * 0.25, act_r,
                                 key=pygame.K_RETURN, tap_only=True),
                    pause_btn,
                ]
            elif sm == "m7_farm":
                # M7 farmyard chores & goat rescue: stick + USE (E) + ACT (SPACE) + Pause.
                act_r = unit * 1.12
                rx = dw - pad - act_r - unit * 0.40
                ry = dh - pad - act_r - unit * 0.30
                self._buttons = [
                    _TouchButton("use", "USE", rx, ry, act_r, key=pygame.K_e),
                    _TouchButton("act", "ACT", rx - act_r * 1.95, ry - act_r * 0.12,
                                 sub_r * 1.12, key=pygame.K_SPACE, accent="ads"),
                    pause_btn,
                ]
            elif self._is_walk or sm == "walk":
                # Prologue walking sim: clean movement stick + big USE + Pause only.
                use_r = unit * 1.15
                self._buttons = [
                    _TouchButton("use", "USE", dw - pad - use_r - unit * 0.45,
                                 dh - pad - use_r - unit * 0.35, use_r,
                                 key=pygame.K_e),
                    pause_btn,
                ]
            elif sm == "m8_flight":
                # M8 Duty Last Flight door gunner: FIRE + ADS + FLARE (F) + Pause.
                fire_r = unit * 1.28
                rx = dw - pad - fire_r - unit * 0.40
                ry = dh - pad - fire_r - unit * 0.30
                self._buttons = [
                    _TouchButton("fire", "FIRE", rx, ry, fire_r,
                                 mouse_button=1, accent="fire"),
                    _TouchButton("ads", "ADS", rx - fire_r * 1.90, ry - fire_r * 0.04,
                                 sub_r * 1.08, mouse_button=3, toggle_ads=True, accent="ads"),
                    _TouchButton("flare", "FLR", rx - fire_r * 0.22, ry - fire_r * 1.80,
                                 sub_r * 1.08, key=pygame.K_f, tap_only=True, accent="ads"),
                    pause_btn,
                ]
            elif sm == "m8_ridge":
                # M8 Duty Northern Ridge sniper: FIRE + non-toggle ZOOM (RMB) + BREATH (Shift).
                fire_r = unit * 1.28
                rx = dw - pad - fire_r - unit * 0.40
                ry = dh - pad - fire_r - unit * 0.30
                self._buttons = [
                    _TouchButton("fire", "FIRE", rx, ry, fire_r,
                                 mouse_button=1, accent="fire"),
                    _TouchButton("zoom", "ZOOM", rx - fire_r * 1.90, ry - fire_r * 0.04,
                                 sub_r * 1.08, mouse_button=3, tap_only=True, accent="ads"),
                    _TouchButton("breath", "BRTH", rx - fire_r * 0.22, ry - fire_r * 1.80,
                                 sub_r * 1.06, key=pygame.K_LSHIFT, accent="ads"),
                    pause_btn,
                ]
            elif sm == "m8_kill":
                # M8 Revenge Vasile standoff: FIRE, LOWER (the choice after it) + drag-aim + Pause.
                fire_r = unit * 1.28
                rx = dw - pad - fire_r - unit * 0.40
                ry = dh - pad - fire_r - unit * 0.30
                self._buttons = [
                    _TouchButton("fire", "FIRE", rx, ry, fire_r,
                                 mouse_button=1, accent="fire"),
                    _TouchButton("lower", "LOWER", pad + fire_r + unit * 0.40, ry,
                                 sub_r * 1.20, mouse_button=3, tap_only=True),
                    pause_btn,
                ]
            elif sm == "m8_chase":
                # M8 Revenge tractor chase: stick + FIRE + ADS + DODGE (SPACE) + R + USE (repair).
                fire_r = unit * 1.24
                rx = dw - pad - fire_r - unit * 0.40
                ry = dh - pad - fire_r - unit * 0.30
                self._buttons = [
                    _TouchButton("fire", "FIRE", rx, ry, fire_r,
                                 mouse_button=1, accent="fire"),
                    _TouchButton("ads", "ADS", rx - fire_r * 1.90, ry - fire_r * 0.04,
                                 sub_r * 1.08, mouse_button=3, toggle_ads=True, accent="ads"),
                    _TouchButton("dodge", "DDG", rx - fire_r * 2.95, ry - fire_r * 1.10,
                                 sub_r * 1.04, key=pygame.K_SPACE, tap_only=True, accent="ads"),
                    _TouchButton("reload", "R", rx - fire_r * 1.18, ry - fire_r * 1.58,
                                 sub_r, key=pygame.K_r),
                    _TouchButton("use", "USE", rx + fire_r * 0.28, ry - fire_r * 1.86,
                                 sub_r, key=pygame.K_e),
                    pause_btn,
                ]
            elif sm == "m6_train":
                # M6 train shootout: stick (A/D shift, S crouch) + FIRE + ADS + R + Pause.
                fire_r = unit * 1.24
                rx = dw - pad - fire_r - unit * 0.40
                ry = dh - pad - fire_r - unit * 0.30
                self._buttons = [
                    _TouchButton("fire", "FIRE", rx, ry, fire_r,
                                 mouse_button=1, accent="fire"),
                    _TouchButton("ads", "ADS", rx - fire_r * 1.90, ry - fire_r * 0.04,
                                 sub_r * 1.08, mouse_button=3, toggle_ads=True, accent="ads"),
                    _TouchButton("reload", "R", rx - fire_r * 1.18, ry - fire_r * 1.58,
                                 sub_r, key=pygame.K_r),
                    pause_btn,
                ]
            elif self._is_3d:
                # 3D walkable combat (M6 Yard, M7 Raid, M8 Trap/Mansion, Multiplayer):
                # Large FIRE (with drag-to-aim) + tap-to-toggle ADS + clean outer arc.
                fire_r = unit * 1.24
                rx = dw - pad - fire_r - unit * 0.40
                ry = dh - pad - fire_r - unit * 0.30
                btns = [
                    _TouchButton("fire", "FIRE", rx, ry, fire_r,
                                 mouse_button=1, accent="fire"),
                    _TouchButton("ads", "ADS", rx - fire_r * 1.90, ry - fire_r * 0.04,
                                 sub_r * 1.08, mouse_button=3, toggle_ads=True, accent="ads"),
                    _TouchButton("reload", "R", rx - fire_r * 1.18, ry - fire_r * 1.58,
                                 sub_r, key=pygame.K_r),
                    _TouchButton("use", "USE", rx + fire_r * 0.28, ry - fire_r * 1.86,
                                 sub_r, key=pygame.K_e),
                    _TouchButton("melee", "V", rx - fire_r * 3.22, ry + fire_r * 0.62,
                                 sub_r * 0.90, key=pygame.K_v, tap_only=True),
                ]
                if sm == "m6_yard":
                    btns.append(_TouchButton(
                        "yard_melee", "MEL", rx - fire_r * 2.78, ry - fire_r * 1.18,
                        sub_r * 0.92, key=pygame.K_f, tap_only=True,
                    ))
                else:
                    btns.append(_TouchButton(
                        "gun_butt", "MEL", rx - fire_r * 2.30, ry - fire_r * 2.35,
                        sub_r * 0.88, tap_only=True,
                        key=pygame.K_c if sm in ("mp", "mp_defusal") else pygame.K_f,
                    ))
                if sm == "m7_raid":
                    btns.append(_TouchButton(
                        "crouch", "CRCH", rx - fire_r * 2.78, ry - fire_r * 1.18,
                        sub_r * 0.90, key=pygame.K_c, toggle_key=True, accent="ads",
                    ))
                elif sm != "m6_yard":
                    btns.append(_TouchButton(
                        "wep", "WEP", rx - fire_r * 2.78, ry - fire_r * 1.18,
                        sub_r * 0.86, key=pygame.K_q, tap_only=True,
                    ))
                    if sm == "m8_walk3d":
                        btns.append(_TouchButton(
                            "crouch", "CRCH", rx - fire_r * 3.60, ry - fire_r * 0.15,
                            sub_r * 0.88, key=pygame.K_c, toggle_key=True, accent="ads",
                        ))
                    elif sm in ("mp", "mp_defusal"):
                        btns.append(_TouchButton(
                            "drop", "DRP", rx - fire_r * 3.60, ry - fire_r * 0.15,
                            sub_r * 0.84, key=pygame.K_g, tap_only=True,
                        ))
                        btns.append(_TouchButton(
                            "tab", "TAB", dw - pad - sub_r * 2.75, pad + sub_r * 0.85,
                            sub_r * 0.78, key=pygame.K_TAB,
                        ))
                        if sm == "mp_defusal":
                            btns.append(_TouchButton(
                                "buy", "BUY", dw - pad - sub_r * 4.65, pad + sub_r * 0.85,
                                sub_r * 0.82, key=pygame.K_b, tap_only=True, accent="ads",
                            ))
                btns.append(pause_btn)
                self._buttons = btns
            else:
                # 2D top-down combat (M1-M6):
                # Twin-stick 360-degree FIRE Stick + decluttered context-aware arc
                # (no misleading ADS button; MOL/BRK/WEP only appear when available).
                fire_r = unit * 1.32
                rx = dw - pad - fire_r - unit * 0.50
                ry = dh - pad - fire_r - unit * 0.32
                btns = [
                    _TouchButton("fire", "FIRE", rx, ry, fire_r,
                                 mouse_button=1, accent="fire"),
                    _TouchButton("use", "USE", rx + fire_r * 0.22, ry - fire_r * 1.82,
                                 sub_r * 1.04, key=pygame.K_e),
                    _TouchButton("reload", "R", rx - fire_r * 1.16, ry - fire_r * 1.58,
                                 sub_r, key=pygame.K_r),
                    _TouchButton("melee", "V", rx - fire_r * 2.02, ry + fire_r * 0.58,
                                 sub_r * 0.92, key=pygame.K_v, tap_only=True),
                ]
                if self._has_molotov:
                    btns.append(_TouchButton(
                        "molotov", "MOL", rx - fire_r * 2.12, ry - fire_r * 0.68,
                        sub_r * 0.96, key=pygame.K_g, tap_only=True,
                    ))
                if self._has_brick:
                    bx = rx - fire_r * (3.18 if self._has_molotov else 2.12)
                    by = ry - fire_r * (0.28 if self._has_molotov else 0.68)
                    btns.append(_TouchButton(
                        "brick", "BRK", bx, by, sub_r * 0.92, key=pygame.K_q, tap_only=True,
                    ))
                if self._can_swap_wep:
                    has_throw = self._has_molotov or self._has_brick
                    wx = rx - fire_r * (3.14 if has_throw else 2.12)
                    wy = ry - fire_r * (1.52 if has_throw else 0.68)
                    btns.append(_TouchButton(
                        "wep", "WEP", wx, wy, sub_r * 0.88, key=pygame.K_q, tap_only=True,
                    ))
                btns.append(pause_btn)
                self._buttons = btns
                self._fire_stick_surfs = _render_fire_stick_sprites(
                    int(round(fire_r)), self._font_small or self._font_label
                )
            self._stick_surfs = _render_stick_sprites(int(round(self._stick_r)))
        elif mode == "cine":
            sub_r = unit * 0.78
            self._buttons = [
                _TouchButton("next", "NEXT", dw - pad - sub_r * 1.1,
                             dh - pad - sub_r * 1.0, sub_r,
                             key=pygame.K_SPACE, tap_only=True),
                _TouchButton("pause", "II", dw - pad - sub_r * 0.85,
                             pad + sub_r * 0.85, sub_r * 0.78,
                             key=pygame.K_ESCAPE, tap_only=True),
            ]
            self._stick_surfs = None
        else:
            self._stick_surfs = None
            # Show BACK on every subscreen/modal except MENU (has EXIT) and PAUSED (has RESUME/QUIT).
            if self._state not in ("MENU", "PAUSED") or self._modal_ui:
                sub_r = unit * 0.66
                self._buttons = [
                    _TouchButton("back", "BACK", dw - pad - sub_r * 0.9,
                                 pad + sub_r * 0.9, sub_r * 0.82,
                                 key=pygame.K_ESCAPE, tap_only=True),
                ]

        # Pre-render every button's idle & active sprites once for this layout.
        for btn in self._buttons:
            r = max(12, int(round(btn.radius)))
            use_font = self._font_small if len(btn.label) >= 4 and r < 34 else self._font_label
            if btn.accent == "fire":
                bg_idle, bg_hot = _COL_FIRE_BG, _COL_FIRE_ACTIVE
            elif btn.accent == "ads":
                bg_idle, bg_hot = _COL_RING_BG, _COL_ADS_ON_BG
            else:
                bg_idle, bg_hot = _COL_RING_BG, _COL_BTN_HOT_BG
            btn.surf_idle = _render_button_sprite(r, btn.label, bg_idle, _COL_RING_BORDER, use_font)
            btn.surf_hot = _render_button_sprite(r, btn.label, bg_hot, _COL_RING_ACTIVE, use_font)
            if btn.id == "use":
                btn.surf_pulse = _render_button_sprite(
                    r, btn.label, _COL_USE_PULSE_BG, _COL_USE_PULSE_BORDER, use_font
                )

        # Pre-render desktop preview badge once.
        if not is_android() and self._font_small is not None and self._badge_surf is None:
            txt = self._font_small.render("ANDROID PREVIEW", False, _COL_BADGE_FG)
            bw, bh = txt.get_size()
            badge = pygame.Surface((bw + 12, bh + 6), pygame.SRCALPHA)
            pygame.draw.rect(badge, _COL_BADGE_BG, badge.get_rect(), border_radius=3)
            pygame.draw.rect(badge, (70, 140, 100, 170), badge.get_rect(), 1, border_radius=3)
            badge.blit(txt, (6, 3))
            self._badge_surf = _opt_alpha(badge)

    # ── Event construction ────────────────────────────────────────────────
    def _make_press_event(self, btn: _TouchButton) -> pygame.event.Event | None:
        if btn.key is not None:
            return pygame.event.Event(
                pygame.KEYDOWN, key=btn.key, mod=0, unicode="", synthetic=True
            )
        if btn.mouse_button is not None:
            pos = self._canvas_aim_in_window()
            return pygame.event.Event(
                pygame.MOUSEBUTTONDOWN, pos=pos, button=btn.mouse_button, synthetic=True
            )
        return None

    def _make_release_event(self, btn: _TouchButton) -> pygame.event.Event | None:
        if btn.key is not None:
            return pygame.event.Event(
                pygame.KEYUP, key=btn.key, mod=0, synthetic=True
            )
        if btn.mouse_button is not None:
            pos = self._canvas_aim_in_window()
            return pygame.event.Event(
                pygame.MOUSEBUTTONUP, pos=pos, button=btn.mouse_button, synthetic=True
            )
        return None

    def _canvas_aim_in_window(self) -> tuple[int, int]:
        if self._pointer_canvas is None:
            return pygame.mouse.get_pos()
        disp = pygame.display.get_surface()
        if disp is None:
            return self._pointer_canvas
        from core.config import WIDTH, HEIGHT, letterbox_rect
        ox, oy, sw, sh = letterbox_rect(*disp.get_size())
        wx = int(ox + (self._pointer_canvas[0] / max(1, WIDTH)) * sw)
        wy = int(oy + (self._pointer_canvas[1] / max(1, HEIGHT)) * sh)
        return (wx, wy)

    def _window_to_canvas(self, wx: float, wy: float, display_size: tuple[int, int] | None = None) -> tuple[int, int]:
        from core.config import window_to_canvas
        return window_to_canvas(wx, wy, display_size)

    def _update_stick(self, x: float, y: float) -> None:
        dx = x - self._stick_anchor_cx
        dy = y - self._stick_anchor_cy
        dist = math.hypot(dx, dy)
        if dist > self._stick_r and dist > 1e-6:
            dx = dx / dist * self._stick_r
            dy = dy / dist * self._stick_r
        self._stick_dx = dx / max(1.0, self._stick_r)
        self._stick_dy = dy / max(1.0, self._stick_r)

    def _find_button_by_id(self, btn_id: str) -> _TouchButton | None:
        for btn in self._buttons:
            if btn.id == btn_id:
                return btn
        return None

    def _update_fire_stick(self, btn: _TouchButton, x: float, y: float) -> None:
        ax, ay = self._fire_anchor_xy if self._fire_anchor_xy is not None else (btn.cx, btn.cy)
        dx = x - ax
        dy = y - ay
        r = max(1.0, btn.radius)
        dist = math.hypot(dx, dy)
        if dist > r and dist > 1e-6:
            dx = dx / dist * r
            dy = dy / dist * r
            dist = r
        mag = dist / r
        if mag > self._fire_stick_max_mag:
            self._fire_stick_max_mag = mag
        if mag < 0.28:
            self._fire_stick_dx = 0.0
            self._fire_stick_dy = 0.0
        else:
            self._fire_stick_dx = dx / r
            self._fire_stick_dy = dy / r

    def _effective_look_scale(self, dx: float, dy: float) -> float:
        """COD-Mobile style smooth acceleration curve + Settings sens + ADS & target damping."""
        try:
            from core.user_settings import SETTINGS
            user_sens = float(getattr(SETTINGS, "mouse_sensitivity", 1.0) or 1.0)
        except Exception:
            user_sens = 1.0
        speed = math.hypot(dx, dy)
        accel = 0.70 + 0.42 * min(1.0, speed / 18.0)
        scale = self._look_sens * user_sens * accel
        if self._ads_toggled:
            scale *= 0.52
        try:
            from . import aim_assist as _aa
            if _aa.is_3d_target_under_reticle():
                scale *= 0.62
        except Exception:
            pass
        return scale

    # ── Pointer dispatch ──────────────────────────────────────────────────
    def _on_down(
        self,
        pointer_id: int,
        x: float,
        y: float,
        dw: int,
        dh: int,
        *,
        from_finger: bool,
    ) -> tuple[bool, list[pygame.event.Event]]:
        self._ensure_layout(dw, dh)
        emitted: list[pygame.event.Event] = []

        # 1. Explicit overlay buttons take priority.
        for btn in self._buttons:
            if btn.contains(x, y):
                if btn.pressed_by is not None and btn.pressed_by != pointer_id:
                    return (True, emitted)
                if btn.toggle_ads:
                    # COD-Mobile style tap-to-toggle ADS (no 3-finger claw needed).
                    btn.pressed_by = pointer_id
                    self._ads_toggled = not self._ads_toggled
                    pos = self._canvas_aim_in_window()
                    emitted.append(pygame.event.Event(
                        pygame.MOUSEBUTTONDOWN if self._ads_toggled else pygame.MOUSEBUTTONUP,
                        pos=(int(pos[0]), int(pos[1])),
                        button=3,
                        synthetic=True,
                    ))
                    return (True, emitted)
                if btn.toggle_key and btn.key is not None:
                    btn.pressed_by = pointer_id
                    self._crouch_toggled = not self._crouch_toggled
                    emitted.append(pygame.event.Event(
                        pygame.KEYDOWN if self._crouch_toggled else pygame.KEYUP,
                        key=btn.key, mod=0, unicode="", synthetic=True,
                    ))
                    return (True, emitted)
                btn.pressed_by = pointer_id
                if btn.id == "reload" and self._ads_toggled:
                    self._ads_toggled = False
                    pos = self._canvas_aim_in_window()
                    emitted.append(pygame.event.Event(
                        pygame.MOUSEBUTTONUP, pos=(int(pos[0]), int(pos[1])),
                        button=3, synthetic=True,
                    ))
                if btn.id == "fire":
                    self._fire_drag_last = (x, y)
                    self._fire_anchor_xy = (x, y)
                    self._fire_pressed_at = time.monotonic()
                    self._fire_stick_dx = 0.0
                    self._fire_stick_dy = 0.0
                    self._fire_stick_max_mag = 0.0
                    if not self._is_3d:
                        self._fire_tap_snap = True
                        try:
                            from . import aim_assist as _aa
                            _aa.compute_2d_aim(self, self._state, force_360_snap=True)
                        except Exception:
                            pass
                ev = self._make_press_event(btn)
                if ev is not None:
                    emitted.append(ev)
                return (True, emitted)

        # 2. Combat mode: floating left movement stick + right-side look/aim.
        if self._mode() == "combat":
            if self._scene_mode in ("beat", "cine_hold"):
                if from_finger:
                    self._pointer_canvas = self._window_to_canvas(x, y, (dw, dh))
                    self._ui_finger = pointer_id
                    self._ui_last_xy = (x, y)
                    emitted.append(pygame.event.Event(
                        pygame.MOUSEBUTTONDOWN, pos=(int(x), int(y)),
                        button=1, synthetic=True,
                    ))
                    return (True, emitted)
                return (False, emitted)
            has_stick = self._has_move_stick()
            dx = x - self._stick_cx
            dy = y - self._stick_cy
            if has_stick and self._stick_finger is None:
                in_home = math.hypot(dx, dy) <= self._stick_r * 1.25
                in_left_zone = (x <= dw * 0.44 and y >= dh * 0.14)
                if in_home or in_left_zone:
                    self._stick_finger = pointer_id
                    if in_home:
                        self._stick_anchor_cx = self._stick_cx
                        self._stick_anchor_cy = self._stick_cy
                        self._update_stick(x, y)
                    else:
                        margin = self._stick_r * 0.72
                        self._stick_anchor_cx = max(margin, min(dw * 0.44, x))
                        self._stick_anchor_cy = max(margin + dh * 0.12, min(dh - margin, y))
                        self._stick_dx = 0.0
                        self._stick_dy = 0.0
                    return (True, emitted)
            if self._aim_finger is None and (not has_stick or x > dw * 0.35):
                self._aim_finger = pointer_id
                self._aim_anchor_xy = (x, y)
                self._aim_last_xy = (x, y)
                if self._is_3d:
                    self._pointer_canvas = self._window_to_canvas(x, y, (dw, dh))
                return (True, emitted)
            return (False, emitted)

        # 3. Non-combat (menu / cine / modal minigame): direct authoritative touch.
        if from_finger:
            self._pointer_canvas = self._window_to_canvas(x, y, (dw, dh))
            self._ui_finger = pointer_id
            self._ui_last_xy = (x, y)
            emitted.append(pygame.event.Event(
                pygame.MOUSEBUTTONDOWN,
                pos=(int(x), int(y)),
                button=1,
                synthetic=True,
            ))
            return (True, emitted)

        return (False, emitted)

    def _on_motion(
        self,
        pointer_id: int,
        x: float,
        y: float,
        dw: int,
        dh: int,
    ) -> tuple[bool, list[pygame.event.Event]]:
        emitted: list[pygame.event.Event] = []
        if pointer_id == self._stick_finger:
            self._update_stick(x, y)
            if self._scene_mode == "m8_chase":
                dir_x = -1 if self._stick_dx < -0.45 else (1 if self._stick_dx > 0.45 else 0)
                if dir_x != 0 and dir_x != self._stick_prev_dir_x:
                    emitted.append(pygame.event.Event(
                        pygame.KEYDOWN,
                        key=pygame.K_a if dir_x < 0 else pygame.K_d,
                        mod=0, unicode="", synthetic=True,
                    ))
                self._stick_prev_dir_x = dir_x
            return (True, emitted)

        if pointer_id == self._aim_finger:
            if self._is_3d:
                self._pointer_canvas = self._window_to_canvas(x, y, (dw, dh))
                if self._aim_last_xy is not None:
                    raw_dx = x - self._aim_last_xy[0]
                    raw_dy = y - self._aim_last_xy[1]
                    sc = self._effective_look_scale(raw_dx, raw_dy)
                    rdx = int(round(raw_dx * sc))
                    rdy = int(round(raw_dy * sc))
                    if rdx or rdy:
                        emitted.append(pygame.event.Event(
                            pygame.MOUSEMOTION,
                            pos=(int(x), int(y)),
                            rel=(rdx, rdy),
                            buttons=(0, 0, 1 if self._ads_toggled else 0),
                            synthetic=True,
                        ))
            elif self._aim_anchor_xy is not None:
                # 2D top-down: dragging right half acts as a free floating 360° aim stick
                # once dragged past the deadzone (stray taps do not break lock).
                adx = x - self._aim_anchor_xy[0]
                ady = y - self._aim_anchor_xy[1]
                r = max(36.0, self._stick_r * 0.85)
                dist = math.hypot(adx, ady)
                if dist > r and dist > 1e-6:
                    adx = adx / dist * r
                    ady = ady / dist * r
                    dist = r
                if (dist / r) >= 0.28:
                    self._fire_stick_dx = adx / r
                    self._fire_stick_dy = ady / r
                else:
                    self._fire_stick_dx = 0.0
                    self._fire_stick_dy = 0.0
                if self._aim_last_xy is not None:
                    rdx = int(round(x - self._aim_last_xy[0]))
                    rdy = int(round(y - self._aim_last_xy[1]))
                    if rdx or rdy:
                        emitted.append(pygame.event.Event(
                            pygame.MOUSEMOTION,
                            pos=(int(x), int(y)),
                            rel=(rdx, rdy),
                            buttons=(0, 0, 0),
                            synthetic=True,
                        ))
            self._aim_last_xy = (x, y)
            return (True, emitted)

        # Drag-to-aim while holding FIRE:
        #   2D top-down -> 360-degree twin-stick aim vector around player
        #   3D combat   -> smooth COD-Mobile look rotation while shooting
        fire_btn = self._find_button_by_id("fire")
        if (
            fire_btn is not None
            and fire_btn.pressed_by == pointer_id
            and self._mode() == "combat"
        ):
            if not self._is_3d:
                self._update_fire_stick(fire_btn, x, y)
            elif self._aim_finger is None and self._fire_drag_last is not None:
                raw_dx = x - self._fire_drag_last[0]
                raw_dy = y - self._fire_drag_last[1]
                sc = self._effective_look_scale(raw_dx, raw_dy)
                rdx = int(round(raw_dx * sc))
                rdy = int(round(raw_dy * sc))
                if rdx or rdy:
                    emitted.append(pygame.event.Event(
                        pygame.MOUSEMOTION,
                        pos=(int(x), int(y)),
                        rel=(rdx, rdy),
                        buttons=(1, 0, 1 if self._ads_toggled else 0),
                        synthetic=True,
                    ))
            self._fire_drag_last = (x, y)
            return (True, emitted)

        if pointer_id == self._ui_finger:
            self._pointer_canvas = self._window_to_canvas(x, y, (dw, dh))
            prev = self._ui_last_xy
            rdx = int(round(x - prev[0])) if prev is not None else 0
            rdy = int(round(y - prev[1])) if prev is not None else 0
            self._ui_last_xy = (x, y)
            emitted.append(pygame.event.Event(
                pygame.MOUSEMOTION,
                pos=(int(x), int(y)),
                rel=(rdx, rdy),
                buttons=(1, 0, 0),
                synthetic=True,
            ))
            return (True, emitted)

        return (False, emitted)

    def _on_up(
        self,
        pointer_id: int,
        x: float | None = None,
        y: float | None = None,
        dw: int = 0,
        dh: int = 0,
    ) -> tuple[bool, list[pygame.event.Event]]:
        consumed = False
        emitted: list[pygame.event.Event] = []

        if pointer_id == self._stick_finger:
            self._stick_finger = None
            self._stick_dx = 0.0
            self._stick_dy = 0.0
            self._stick_prev_dir_x = 0
            self._stick_anchor_cx = self._stick_cx
            self._stick_anchor_cy = self._stick_cy
            consumed = True

        if pointer_id == self._aim_finger:
            self._aim_finger = None
            self._aim_anchor_xy = None
            self._aim_last_xy = None
            fire_btn = self._find_button_by_id("fire")
            if fire_btn is None or fire_btn.pressed_by is None:
                self._fire_stick_dx = 0.0
                self._fire_stick_dy = 0.0
            consumed = True

        for btn in self._buttons:
            if btn.pressed_by == pointer_id:
                btn.pressed_by = None
                if btn.toggle_ads or btn.toggle_key:
                    # Release finger without untoggling ADS/crouch!
                    consumed = True
                    continue
                if btn.id == "fire":
                    self._fire_drag_last = None
                    self._fire_anchor_xy = None
                    self._fire_stick_dx = 0.0
                    self._fire_stick_dy = 0.0
                    self._fire_stick_max_mag = 0.0
                    self._fire_pressed_at = 0.0
                ev = self._make_release_event(btn)
                if ev is not None:
                    emitted.append(ev)
                consumed = True

        if pointer_id == self._ui_finger:
            if x is not None and y is not None and dw > 0 and dh > 0:
                self._pointer_canvas = self._window_to_canvas(x, y, (dw, dh))
                pos = (int(x), int(y))
            else:
                last = self._ui_last_xy or self._canvas_aim_in_window()
                pos = (int(last[0]), int(last[1]))
            self._ui_finger = None
            self._ui_last_xy = None
            emitted.append(pygame.event.Event(
                pygame.MOUSEBUTTONUP,
                pos=pos,
                button=1,
                synthetic=True,
            ))
            consumed = True

        return (consumed, emitted)

    def process_event(
        self,
        event: pygame.event.Event,
        current_state: str,
    ) -> tuple[bool, list[pygame.event.Event]]:
        """Process a touch/mouse/lifecycle event.

        Returns ``(consumed, emitted_events)``. Callers should skip dispatching
        the original event when ``consumed`` is True and immediately dispatch
        every event in ``emitted_events`` in the same frame so first taps never
        lag or collide with stale coordinates.
        """
        if getattr(event, "synthetic", False):
            return (False, [])

        self.set_state(
            current_state,
            mp_live=self._mp_live,
            modal_ui=self._modal_ui,
        )

        # Lifecycle / focus / resize: release stuck fingers cleanly.
        etype = event.type
        if (
            etype in (pygame.VIDEORESIZE, _EV_WIN_SIZE, _EV_WIN_RESIZED, _EV_FOCUS_LOST, _EV_BG)
            or (etype == pygame.ACTIVEEVENT and getattr(event, "gain", 1) == 0)
        ):
            return (False, self._release_all())

        # Android hardware Back button -> ESC.
        if etype in (pygame.KEYDOWN, pygame.KEYUP) and getattr(event, "key", None) == _K_AC_BACK:
            return (True, [pygame.event.Event(
                etype, key=pygame.K_ESCAPE, mod=0, unicode="", synthetic=True
            )])

        # Android soft keyboard text input -> KEYDOWN(unicode=ch) so all text boxes work.
        if is_android() and etype == getattr(pygame, "TEXTINPUT", -1):
            txt = str(getattr(event, "text", "") or "")
            out = [
                pygame.event.Event(pygame.KEYDOWN, key=0, mod=0, unicode=ch, synthetic=True)
                for ch in txt if ch.isprintable()
            ]
            return (bool(out), out)

        # Defense-in-depth on real Android: ignore SDL2's auto-synthesized
        # touch-mouse events so taps never double-fire.
        if is_android() and etype in (
            pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION
        ) and getattr(event, "touch", False):
            return (True, [])

        disp = pygame.display.get_surface()
        if disp is None:
            return (False, [])
        dw, dh = disp.get_size()

        if etype == pygame.FINGERDOWN:
            x = max(0.0, min(float(dw), event.x * dw))
            y = max(0.0, min(float(dh), event.y * dh))
            return self._on_down(event.finger_id, x, y, dw, dh, from_finger=True)

        if etype == pygame.FINGERMOTION:
            x = max(0.0, min(float(dw), event.x * dw))
            y = max(0.0, min(float(dh), event.y * dh))
            return self._on_motion(event.finger_id, x, y, dw, dh)

        if etype == pygame.FINGERUP:
            x = max(0.0, min(float(dw), event.x * dw))
            y = max(0.0, min(float(dh), event.y * dh))
            return self._on_up(event.finger_id, x, y, dw, dh)

        # Desktop Mobile Preview: allow left-mouse interaction with the controls.
        if not is_android():
            if etype == pygame.MOUSEBUTTONDOWN and event.button == 1:
                return self._on_down(-1, event.pos[0], event.pos[1], dw, dh, from_finger=False)
            if etype == pygame.MOUSEMOTION:
                return self._on_motion(-1, event.pos[0], event.pos[1], dw, dh)
            if etype == pygame.MOUSEBUTTONUP and event.button == 1:
                return self._on_up(-1, event.pos[0], event.pos[1], dw, dh)

        return (False, [])

    def handle_event(self, event: pygame.event.Event, current_state: str) -> bool:
        """Backward-compatible wrapper that posts emitted events to pygame's queue."""
        consumed, emitted = self.process_event(event, current_state)
        for ev in emitted:
            try:
                pygame.event.post(ev)
            except Exception:
                pass
        return consumed

    # ── Input queries ─────────────────────────────────────────────────────
    def forced_keys(self) -> frozenset[int]:
        """Virtual keycodes currently held by the touch stick or buttons."""
        out: set[int] = set()
        if self._stick_finger is not None:
            dead = 0.22
            if self._stick_dx < -dead:
                out.add(pygame.K_a)
            elif self._stick_dx > dead:
                out.add(pygame.K_d)
            if self._stick_dy < -dead:
                out.add(pygame.K_w)
            elif self._stick_dy > dead:
                out.add(pygame.K_s)
            if math.hypot(self._stick_dx, self._stick_dy) > 0.86:
                out.add(pygame.K_LSHIFT)
        for btn in self._buttons:
            if btn.pressed_by is not None and btn.key is not None and not btn.tap_only and not btn.toggle_key:
                out.add(btn.key)
        if self._crouch_toggled:
            out.add(pygame.K_c)
        return frozenset(out)

    def held_mouse_buttons(self) -> tuple[bool, bool, bool]:
        """``(left, middle, right)`` mouse buttons currently held via touch buttons."""
        b1 = self._ui_finger is not None
        b2 = False
        b3 = bool(self._ads_toggled and self._is_3d)
        for btn in self._buttons:
            if btn.pressed_by is not None and btn.mouse_button is not None and not btn.toggle_ads and not btn.tap_only:
                if btn.mouse_button == 1:
                    b1 = True
                elif btn.mouse_button == 2:
                    b2 = True
                elif btn.mouse_button == 3:
                    b3 = True
        return (b1, b2, b3)

    def move_stick_vector(self) -> tuple[float, float, float]:
        """Return ``(dx, dy, magnitude)`` of the left movement stick."""
        if self._stick_finger is None:
            return (0.0, 0.0, 0.0)
        return (self._stick_dx, self._stick_dy, math.hypot(self._stick_dx, self._stick_dy))

    def fire_stick_vector(self) -> tuple[float, float, float, bool]:
        """Return ``(dx, dy, magnitude, fire_held)`` of the right 2D twin-stick."""
        fire_btn = self._find_button_by_id("fire")
        fire_held = bool(fire_btn is not None and fire_btn.pressed_by is not None)
        mag = math.hypot(self._fire_stick_dx, self._fire_stick_dy)
        return (self._fire_stick_dx, self._fire_stick_dy, mag, fire_held)

    def should_auto_fire_2d(self) -> bool:
        """True while holding/dragging the 2D FIRE stick to fire continuously (incl. semi-auto)."""
        if self._mode() != "combat" or self._is_3d or self._is_walk:
            return False
        fire_btn = self._find_button_by_id("fire")
        if fire_btn is None or fire_btn.pressed_by is None:
            return False
        mag = math.hypot(self._fire_stick_dx, self._fire_stick_dy)
        if mag >= 0.26:
            return True
        return (time.monotonic() - self._fire_pressed_at) >= 0.16

    def set_aim_canvas(self, ax: int, ay: int) -> None:
        """Set authoritative 1000x700 combat aim coordinates (driven by mobile.aim_assist)."""
        self._pointer_canvas = (int(ax), int(ay))

    def ads_toggled(self) -> bool:
        return bool(self._ads_toggled)

    def pointer_canvas(self) -> tuple[int, int] | None:
        """Live 1000x700 canvas pointer from touch input.

        On real Android this is authoritative in ALL modes (menu, cutscene,
        modal minigames, combat). On desktop Mobile Preview it only overrides
        the OS mouse while virtual combat aiming is active.
        """
        if is_android():
            return self._pointer_canvas
        if self._mode() == "combat":
            return self._pointer_canvas
        return None

    def virtual_mouse(self) -> tuple[int, int] | None:
        """Backward-compatible alias for combat virtual aim."""
        if self._mode() != "combat":
            return None
        return self._pointer_canvas

    # ── Optional Mobile Perf HUD ──────────────────────────────────────────
    def perf_hud_enabled(self) -> bool:
        if os.environ.get("ACA_MOBILE_PERF", "").strip() == "1":
            return True
        try:
            from core.user_settings import SETTINGS
            return bool(getattr(SETTINGS, "mobile_perf_hud", False))
        except Exception:
            return False

    def record_perf(
        self,
        frame_ms: float,
        sim_ms: float,
        draw_ms: float,
        pres_ms: float,
        flip_ms: float,
    ) -> None:
        if not self.perf_hud_enabled():
            return
        fms = max(1.0, float(frame_ms))
        fps = 1000.0 / fms
        ema = self._perf_ema
        a = 0.15
        ema["fps"] = ema["fps"] * (1.0 - a) + fps * a
        ema["sim"] = ema["sim"] * (1.0 - a) + sim_ms * a
        ema["draw"] = ema["draw"] * (1.0 - a) + draw_ms * a
        ema["pres"] = ema["pres"] * (1.0 - a) + pres_ms * a
        ema["flip"] = ema["flip"] * (1.0 - a) + flip_ms * a
        # Rolling ~2 s window (120 frames) for true floor / MIN FPS visibility.
        if fms < 200.0:
            win = self._perf_win
            win.append(fms)
            if len(win) > 120:
                del win[0]
            self._perf_min_fps = 1000.0 / max(win)

    def _draw_perf_hud(self, display_surf: pygame.Surface) -> pygame.Rect | None:
        if not self.perf_hud_enabled():
            return None
        now = time.monotonic()
        if self._perf_surf is None or (now - self._perf_last_render) >= 0.25:
            self._perf_last_render = now
            if self._perf_font is None:
                self._perf_font = _load_overlay_font(12)
            dw, dh = display_surf.get_size()
            ema = self._perf_ema
            tier = 0
            mode = "PBO" if os.environ.get("ACA_MOBILE_PBO", "1").strip() != "0" else "SYNC"
            try:
                from game import perf_governor as _pg
                tier = _pg.current_tier()
            except Exception:
                pass
            try:
                from game import topdown3d as _td
                if _td.is_perf_2d_fallback():
                    mode = "2D"
            except Exception:
                pass
            min_fps = self._perf_min_fps
            fps_cap = 60
            try:
                from core.user_settings import SETTINGS
                fps_cap = 30 if int(getattr(SETTINGS, "mobile_fps_cap", 60)) <= 30 else 60
            except Exception:
                pass
            cap_tag = f"/{fps_cap}" if fps_cap <= 30 else ""
            line = (
                f"{ema['fps']:4.1f}{cap_tag} FPS (min {min_fps:4.1f}) | T{tier} {mode} | "
                f"S:{ema['sim']:4.1f} D:{ema['draw']:4.1f} "
                f"P:{ema['pres']:4.1f} F:{ema['flip']:4.1f}ms | {dw}x{dh}"
            )
            txt = self._perf_font.render(line, False, _COL_BADGE_FG)
            bw, bh = txt.get_size()
            box = pygame.Surface((bw + 10, bh + 6), pygame.SRCALPHA)
            warn_fps = 26.0 if fps_cap <= 30 else 45.0
            border = (210, 146, 54, 210) if min_fps < warn_fps else (64, 150, 104, 190)
            pygame.draw.rect(box, (8, 12, 10, 200), box.get_rect(), border_radius=3)
            pygame.draw.rect(box, border, box.get_rect(), 1, border_radius=3)
            box.blit(txt, (5, 3))
            self._perf_surf = _opt_alpha(box)
        if self._perf_surf is not None:
            x = 10
            y = 32 if (not is_android() and self._badge_surf is not None) else 8
            return display_surf.blit(self._perf_surf, (x, y))
        return None

    def dirty_rects(self) -> list[pygame.Rect]:
        """Display-surface rects painted by the overlay over the last 2 frames."""
        if not self._dirty_prev2:
            return self._dirty_prev
        return self._dirty_prev + self._dirty_prev2

    # ── Rendering (compact pre-rendered sprite blits only) ────────────────
    def draw(self, display_surf: pygame.Surface) -> None:
        dw, dh = display_surf.get_size()
        self._ensure_layout(dw, dh)
        drawn: list[pygame.Rect] = []

        if self._badge_surf is not None and not is_android():
            drawn.append(display_surf.blit(self._badge_surf, (10, 8)))

        if self._has_move_stick() and self._stick_surfs is not None:
            ring_idle, ring_hot, knob_idle, knob_hot = self._stick_surfs
            active = self._stick_finger is not None
            scx = int(self._stick_anchor_cx if active else self._stick_cx)
            scy = int(self._stick_anchor_cy if active else self._stick_cy)
            ring = ring_hot if active else ring_idle
            drawn.append(
                display_surf.blit(ring, (scx - ring.get_width() // 2, scy - ring.get_height() // 2))
            )
            kx = int(scx + self._stick_dx * self._stick_r * 0.62)
            ky = int(scy + self._stick_dy * self._stick_r * 0.62)
            knob = knob_hot if active else knob_idle
            drawn.append(
                display_surf.blit(knob, (kx - knob.get_width() // 2, ky - knob.get_height() // 2))
            )

        for btn in self._buttons:
            if btn.id == "fire" and not self._is_3d and self._fire_stick_surfs is not None:
                # Render 2D twin-stick directional fire ring + sliding trigger knob!
                f_idle, f_hot, f_knob = self._fire_stick_surfs
                f_active = btn.pressed_by is not None
                ring = f_hot if f_active else f_idle
                bcx, bcy = int(btn.cx), int(btn.cy)
                drawn.append(
                    display_surf.blit(ring, (bcx - ring.get_width() // 2, bcy - ring.get_height() // 2))
                )
                kx = int(bcx + self._fire_stick_dx * btn.radius * 0.56)
                ky = int(bcy + self._fire_stick_dy * btn.radius * 0.56)
                drawn.append(
                    display_surf.blit(f_knob, (kx - f_knob.get_width() // 2, ky - f_knob.get_height() // 2))
                )
                continue
            if btn.toggle_ads:
                spr = btn.surf_hot if (self._ads_toggled or btn.pressed_by is not None) else btn.surf_idle
            elif btn.toggle_key:
                spr = btn.surf_hot if (self._crouch_toggled or btn.pressed_by is not None) else btn.surf_idle
            elif btn.id == "use" and self._near_interact and btn.pressed_by is None and btn.surf_pulse is not None:
                spr = btn.surf_pulse if (int(time.monotonic() * 4.0) % 2 == 0) else btn.surf_idle
            else:
                spr = btn.surf_hot if btn.pressed_by is not None else btn.surf_idle
            if spr is not None:
                drawn.append(
                    display_surf.blit(
                        spr,
                        (int(btn.cx) - spr.get_width() // 2, int(btn.cy) - spr.get_height() // 2),
                    )
                )

        pr = self._draw_perf_hud(display_surf)
        if pr is not None:
            drawn.append(pr)
        self._dirty_prev2 = self._dirty_prev
        self._dirty_prev = drawn


_OVERLAY: TouchOverlay | None = None


def overlay() -> TouchOverlay:
    """Process-wide singleton touch overlay."""
    global _OVERLAY
    if _OVERLAY is None:
        _OVERLAY = TouchOverlay()
    return _OVERLAY
