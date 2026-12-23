"""Mission 0 - FILE 00 // DEPOT 114 (RPE6 Phase 10 D2 proof + full 3D stealth-horror).

Plays: live 3D briefing -> ground-level 3D stealth-horror Depot 114 sweep
(Vault 114 blackout + Witness encounter) -> East Loading Shutter exit ->
3-shot GL HDR outro cutscene.  Zero modifications to ``src/engine/``:
level via ``game.levels``, dialogue via ``engine.dialogue``, outro via
``game.timelines`` + registered renderers, HUD via shared 3D widgets.
"""
from __future__ import annotations

import pygame

from core.config import screen
from core.cutscene_registry import register_scene_renderer
from core.state import STATE
from cutscenes import draw_dialogue_box
from engine.core import now_ms as _now_ms
from engine.dialogue import DialogueRunner
from entities.player import Player
from game import dialogues as _dialogues, levels as _levels, timelines as _timelines

MISSION_ID = "mission0"
_PKG = "m0"
_LEVEL_ID = "mission0.depot"
_DIALOGUE_ID = "mission0.briefing"
_TIMELINE_ID = "mission0.outro"
_SET_ID = "mission0.depot"

_S = {
    "phase": "idle",
    "runner": None,
    "line": None,
    "prev_advance": False,
    "outro_requested": False,
    "unlock_at_ms": None,
}
_VHS_CACHE = {"size": None, "scan": None, "border": None}


class _Host:
    def flag(self, name):
        return bool(_S.get("flags", {}).get(name))

    def var(self, name):
        return _S.get("vars", {}).get(name)

    def set_var(self, name, value):
        _S.setdefault("vars", {})[name] = value

    def emit(self, name, payload=None):
        _S["last_event"] = (name, payload)

    def resolve(self, node):
        return node.get("text", "")

    def speaker_meta(self, speaker):
        return {}


# ── cutscene renderers (registered by scene id) ────────────────────────


def _draw_inspect(surface, t):
    from missions.m0 import outro3d as _o3d
    _o3d.draw_inspect(surface, t)


def _draw_depot3d(surface, t):
    from missions.m0 import outro3d as _o3d
    _o3d.draw_depot3d(surface, t)


def _draw_yard3d(surface, t):
    from missions.m0 import outro3d as _o3d
    _o3d.draw_yard3d(surface, t)


register_scene_renderer(_PKG + "_inspect", _draw_inspect)
register_scene_renderer(_PKG + "_depot3d", _draw_depot3d)
register_scene_renderer(_PKG + "_yard3d", _draw_yard3d)


# ── lifecycle & 3D scene forwarding ────────────────────────────────────


def outro_shots():
    return _timelines.shots(_TIMELINE_ID, [])


def take_outro_request() -> bool:
    if _S["outro_requested"]:
        _S["outro_requested"] = False
        return True
    return False


def complete() -> bool:
    return _S["phase"] == "done"


def handle_event(event):
    from missions.m0 import depot3d as _d3d
    _d3d.handle_event(event)


def set_paused(paused: bool):
    from missions.m0 import depot3d as _d3d
    _d3d.set_paused(paused)


def abort():
    from missions.m0 import depot3d as _d3d
    _S["unlock_at_ms"] = None
    _S["phase"] = "idle"
    STATE.m0_briefing_active = False
    _d3d.abort()


def _play_briefing_line(line):
    try:
        from audio import voice
        if line is not None:
            voice.play_line(getattr(line, "speaker", "") or "",
                            getattr(line, "text", "") or "")
        else:
            voice.cut()
    except Exception:
        pass


def start_mission0(preserve_timer=False):
    from missions.m0 import depot3d as _d3d
    level = _levels.level(_LEVEL_ID)
    tile = level.tile_size
    _S.update(
        phase="briefing",
        outro_requested=False,
        prev_advance=False,
        unlock_at_ms=None,
        flags={},
        vars={},
    )
    STATE.reset()
    STATE.active_mission = "MISSION0"
    STATE.active_mission_operation = "FILE 00 - DEPOT 114"
    STATE.weapons_locked = True
    if not getattr(STATE, "dt", 0.0):
        STATE.dt = 1.0 / 60.0

    # Spawn canonical Player object (synced with DepotScene for ae_mission0_check)
    spawn_xy = (1, 8)
    for obj in level.objects:
        if obj.get("kind") == "spawn" and (obj.get("props") or {}).get("who") == "player":
            tx, ty = obj.get("tile", [1, 8])
            spawn_xy = (int(tx), int(ty))
            break
    px = spawn_xy[0] * tile + tile // 2
    py = spawn_xy[1] * tile + tile // 2
    player = Player(px - 16, py - 16)
    STATE.player = player

    _d3d.begin(level, in_briefing=True)

    runner = DialogueRunner(_dialogues.dialogue(_DIALOGUE_ID), _Host())
    _S["runner"] = runner
    _S["line"] = runner.begin()
    _play_briefing_line(_S["line"])
    STATE.m0_briefing_active = bool(_S["line"])
    STATE._m0_tap_advance = False
    try:
        from core.config import audio
        audio.play("radio_static", volume=0.22)
    except Exception:
        pass
    return player


def _advance_down(keys) -> bool:
    STATE.m0_briefing_active = bool(_S.get("line"))
    if getattr(STATE, "_m0_tap_advance", False):
        STATE._m0_tap_advance = False
        return True
    try:
        return bool(keys[pygame.K_SPACE] or keys[pygame.K_RETURN] or keys[pygame.K_e])
    except Exception:
        return False


def game_update(keys):
    from missions.m0 import depot3d as _d3d
    if _S["phase"] == "briefing":
        STATE.weapons_locked = True
        _d3d.update(keys)
        down = _advance_down(keys)
        if down and not _S["prev_advance"]:
            _S["line"] = _S["runner"].advance()
            if _S["runner"].ended or _S["line"] is None:
                _play_briefing_line(None)
                STATE.m0_briefing_active = False
                STATE.weapons_locked = False
                _S["phase"] = "play"
                _S["unlock_at_ms"] = _now_ms()
                _d3d.unlock_play()
            else:
                _play_briefing_line(_S["line"])
        _S["prev_advance"] = down
        return (0, 0)

    if _S["phase"] != "play":
        return (0, 0)

    _d3d.update(keys)
    if _d3d.scene().done:
        _S["phase"] = "done"
        _S["outro_requested"] = True
    return (0, 0)


def _vhs_layers(size):
    if _VHS_CACHE["size"] == size and _VHS_CACHE["scan"] is not None:
        return _VHS_CACHE["scan"], _VHS_CACHE["border"]
    w, h = size
    scan = pygame.Surface((w, h), pygame.SRCALPHA)
    scan.fill((18, 4, 5, 96))
    for y in range(0, h, 4):
        pygame.draw.line(scan, (0, 0, 0, 48), (0, y), (w, y))
    border = pygame.Surface((w, h), pygame.SRCALPHA)
    pad = 14
    pygame.draw.rect(border, (118, 28, 26, 130), (pad, pad, w - pad * 2, h - pad * 2), 1)
    # Corner tape framing ticks
    ln = 24
    for cx, dx in ((pad, 1), (w - pad - 1, -1)):
        for cy, dy in ((pad, 1), (h - pad - 1, -1)):
            pygame.draw.line(border, (196, 54, 46, 185), (cx, cy), (cx + dx * ln, cy), 2)
            pygame.draw.line(border, (196, 54, 46, 185), (cx, cy), (cx, cy + dy * ln), 2)
    _VHS_CACHE.update(size=size, scan=scan, border=border)
    return scan, border


def _draw_briefing_frame(surface):
    w, h = surface.get_size()
    scan, border = _vhs_layers((w, h))
    surface.blit(scan, (0, 0))
    now = int(_now_ms())
    reduced = bool(getattr(STATE, "reduced_motion", False))
    no_flash = bool(getattr(STATE, "flash_reduction", False))
    # Subtle rare VHS tracking bar (never a strobe)
    if not no_flash and not reduced:
        band_y = int((now * 0.19) % h)
        if (now // 900) % 3 == 0:
            band = pygame.Surface((w, 10), pygame.SRCALPHA)
            band.fill((190, 82, 74, 24))
            surface.blit(band, (0, band_y))
    surface.blit(border, (0, 0))
    try:
        from ui import kit as _kit
        f = _kit.font(11, "bold")
        blink = (now // 620) % 2 == 0
        if blink or no_flash:
            pygame.draw.circle(surface, (206, 48, 42), (34, 32), 4)
        lbl = f.render("ARCHIVE 114  //  PLAYBACK  [Y-6]", True, (198, 128, 118))
        surface.blit(lbl, (46, 25))
    except Exception:
        pass


def game_draw(fcx=0, fcy=0):
    from missions.m0 import depot3d as _d3d
    surface = screen
    _d3d.draw(surface)
    if _S["phase"] == "briefing" and _S["line"] is not None:
        _draw_briefing_frame(surface)
        line = _S["line"]
        txt = getattr(line, "text", "")
        draw_dialogue_box(surface, getattr(line, "speaker", "") or "",
                          txt, len(txt), len(txt))
    elif _S["phase"] == "play" and _S["unlock_at_ms"] is not None:
        age = _now_ms() - _S["unlock_at_ms"]
        if 0.0 <= age < 480.0:
            a = int(210.0 * (1.0 - age / 480.0) ** 1.6)
            if a > 2:
                veil = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
                veil.fill((6, 3, 4, a))
                surface.blit(veil, (0, 0))
        else:
            _S["unlock_at_ms"] = None
    return None
