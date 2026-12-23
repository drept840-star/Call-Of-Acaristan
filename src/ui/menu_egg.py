"""Main Menu clickable safehouse props and diegetic rotary phone lore calls."""
import pygame

from core.config import HEIGHT, SPEAKER_COLORS, WIDTH, audio, get_scaled_mouse
from core import save_system
from engine.core import now_ms as _now_ms
from ui import kit
from ui import menu3d as _menu3d
from ui.widgets import note_hover

_PROP_LABELS = {
    "phone":     "ROTARY PHONE [P]",
    "lamp":      "DESK LAMP",
    "notebook":  "BLACK NOTEBOOK",
    "mug":       "COFFEE MUG",
    "crt":       "ZARYA CRT",
    "corkboard": "ROUTE 12 BOARD",
    "biribel":   "BIRIBEL",
}

_NOTEBOOK_LINES = (
    "LOGBOOK: FT-7742 // IPA PROCUREMENT #8841",
    "MARGIN NOTE: \"THE FIRE BURNS BOTH WAYS.\"",
    "LOOSE LEAF (WATER-DAMAGED): AUTH CODE ...SILE, C.",
    "SCRATCHED IN PENCIL: EXT. 7742  /  EXT. 0012",
)

_MUG_LINES = (
    "COFFEE: COLD SINCE 03:40. STILL DRINKABLE.",
    "STANDARD KRAP ISSUE - NO SUGAR SINCE DAY 4.",
    "BASE STAMP: PROPERTY OF RELAY 07.",
)

_CORK_LINES = (
    "PIN 01: ROUTE 12 CHECKPOINT - DECREE 47 (EXT. 0012)",
    "PIN 02: BALACEANU RECORD - ASSEMBLED Y-6 (EXT. 2019)",
    "PIN 03: KRAP 4 / Y-3 INTAKE ROSTER (EXT. 0003)",
    "PIN 04: KIM KIM BORDER RAIL YARD - 02:15",
)

_RELAY_STATIONS = (
    ("RELAY 07", ""),
    ("RELAY 01", "RELAY 01: CAPITAL GARRISON - SILENT"),
    ("RELAY 02", "RELAY 02: WAREHOUSE DISTRICT - RAIN FADE"),
    ("RELAY 04", "RELAY 04: ROUTE 12 CORRIDOR - CARRIER LOST"),
    ("RELAY 06", "RELAY 06: KIM KIM BORDER - ENCRYPTED (EXT. 0007)"),
)

_CRT_MODES = ("", "vostral", "relay7", "fuego")
_CRT_LABELS = {
    "":        "ZARYA CRT: STANDARD TELEMETRY",
    "vostral": "ZARYA CRT: VOSTRAL ARCHIVE BUFFER [2019]",
    "relay7":  "ZARYA CRT: PIRATE CARRIER DETECTED [0007]",
    "fuego":   "ZARYA CRT: FUEGOTECH REGISTRY [7742]",
    "666":     "ZARYA CRT: SIGNAL CORRUPTION [0666]",
}

_SECRET_CALLS = {
    "4471": {
        "speaker": "SYSTEM",
        "ext": "EXT. 4471 // DIAGNOSTIC",
        "text": "RELAY 07 DIAGNOSTIC // BUILD 4471 VERIFIED. ALL ROUTE 12 LOGS ARCHIVED.",
        "crt_mode": "relay7",
        "biribel_expr": "stern",
        "sfx": "menu_click",
    },
    "0012": {
        "speaker": "INTERCEPT",
        "ext": "EXT. 0012 // ROUTE 12",
        "text": "[AUTH CHAIN] DECREE 47 -> BALACEANU -> VASILE, C. // CORRIDOR CONVOY: GRANTED.",
        "crt_mode": "vostral",
        "biribel_expr": "worried",
        "sfx": "radio_static",
    },
    "7742": {
        "speaker": "IPA DISPATCH",
        "ext": "EXT. 7742 // FUEGOTECH",
        "text": "FUEGOTECH REGISTRY FT-7742..7745 // PROCUREMENT #8841-8844. 'THE FIRE BURNS BOTH WAYS.'",
        "crt_mode": "fuego",
        "biribel_expr": "stern",
        "sfx": "radio_chatter",
    },
    "2019": {
        "speaker": "BALACEANU",
        "ext": "EXT. 2019 // PRIVATE LINE",
        "text": "WHO GAVE YOU THIS NUMBER?! THOSE MEDALS WERE SIGNED BY THE MINISTRY - HANG UP NOW!",
        "crt_mode": "vostral",
        "biribel_expr": "grin",
        "sfx": "radio_static",
    },
    "0003": {
        "speaker": "OLD SQUADMATE",
        "ext": "EXT. 0003 // Y-3 INTAKE",
        "text": "Biribel. Same intake. Don't talk on unencrypted copper - half our class never left Route 12.",
        "crt_mode": "",
        "biribel_expr": "sad",
        "sfx": "radio_chatter",
    },
    "0007": {
        "speaker": "MARU",
        "ext": "EXT. 0007 // PIRATE RELAY",
        "text": "You finally picked up on Seven. Stay off the highway, check the corkboard, burn the book.",
        "crt_mode": "relay7",
        "biribel_expr": "stern",
        "sfx": "radio_static",
    },
    "0666": {
        "speaker": "UNKNOWN",
        "ext": "EXT. 0666 // DEAD CARRIER",
        "text": "...WRONG VAULT, OPERATOR. WE ARE NOT IN THE BASEMENT TONIGHT.",
        "crt_mode": "666",
        "biribel_expr": "surprised",
        "sfx": "terminal_glitch",
    },
    "1989": {
        "speaker": "RADIO VOICE",
        "ext": "EXT. 1989 // ARCHIVE TAPE",
        "text": "'CITIZENS OF ACARISTAN: THE NATIONAL STABILITY DECREE REMAINS IN EFFECT. STAY INDOORS.'",
        "crt_mode": "",
        "biribel_expr": "stern",
        "sfx": "radio_chatter",
    },
}
_SECRET_ALIASES = {"12": "0012", "3": "0003", "7": "0007", "666": "0666"}

_INCOMING_ROTATION = (
    {
        "speaker": "CAPTAIN VASILE",
        "ext": "INCOMING // KRAP VAN",
        "text": "Biribel, van's idling out back. Keep the black notebook dry and get down to Route 12.",
        "crt_mode": "",
        "biribel_expr": "stern",
        "sfx": "radio_chatter",
    },
    {
        "speaker": "VOLKOV",
        "ext": "INCOMING // UNLISTED",
        "text": "Operator - that KRAP code on the loose leaf opened an IPA relay on the first try. Ask why.",
        "crt_mode": "fuego",
        "biribel_expr": "worried",
        "sfx": "radio_static",
    },
    {
        "speaker": "MARU",
        "ext": "INCOMING // RELAY 07",
        "text": "Curfew sweeps start at 22:00. If you're dialing out, try Four-Four-Seven-One or Seven.",
        "crt_mode": "relay7",
        "biribel_expr": "stern",
        "sfx": "radio_static",
    },
)

_PHONE_CARD_RECT = pygame.Rect(WIDTH - 374, 150, 342, 378)


class _EggState:
    def __init__(self):
        self.lamp_on = True
        self.crt_mode = ""
        self.crt_idx = 0
        self.notebook_idx = 0
        self.notebook_glint_ms = -10000
        self.mug_idx = 0
        self.cork_idx = 0
        self.relay_idx = 0
        self.biribel_pokes = 0
        self.biribel_until_ms = 0
        self.biribel_turn_until_ms = 0
        self.biribel_expr = "stern"
        self.brief_msg = ""
        self.brief_until_ms = 0

        self.phone_ringing = False
        self.phone_ring_next_t = 0.0
        self.phone_ring_cycles = 0
        self.menu_idle_t = 0.0
        self.next_ring_at = 18.0
        self.phone_open = False
        self.phone_mode = "dial"
        self.dial_digits = ""
        self.call_entry = None
        self.call_type_t = 0.0
        self.incoming_idx = 0

        self.hovered_prop = None
        self.eyebrow_rect = pygame.Rect(0, 0, 0, 0)
        self.build_rect = pygame.Rect(0, 0, 0, 0)
        self.keypad_rects = {}
        self._portraits = {}


_egg = _EggState()


def _set_brief(msg, dur_ms=4200):
    _egg.brief_msg = msg
    _egg.brief_until_ms = _now_ms() + dur_ms


def _sync_menu3d():
    now = _now_ms()
    talking = (
        _egg.phone_open
        and _egg.phone_mode == "call"
        and _egg.call_entry is not None
        and _egg.call_type_t * 42.0 < len(_egg.call_entry["text"])
    )
    look_cam = now < _egg.biribel_until_ms
    turned = now < _egg.biribel_turn_until_ms
    expr = _egg.biribel_expr if (look_cam or _egg.phone_open) else "stern"
    _menu3d.set_props_state(
        lamp_on=_egg.lamp_on,
        phone_ringing=_egg.phone_ringing,
        phone_active=_egg.phone_open,
        phone_talking=talking,
        biribel_look_cam=look_cam,
        biribel_expr=expr,
        biribel_turned=turned,
        crt_mode=_egg.crt_mode,
        notebook_glint_ms=_egg.notebook_glint_ms,
    )


def _pick_incoming_call():
    cur_idx = save_system.current_slot_index()
    slot = save_system.get_slot(cur_idx)
    if isinstance(slot, dict) and slot.get("occupied") and _egg.incoming_idx == 0:
        last = str(slot.get("last_completed_mission") or "")
        prog = str(slot.get("progress") or "")
        if last == "MISSION_8":
            _egg.incoming_idx += 1
            return {
                "speaker": "BODI",
                "ext": "INCOMING // VALEA SEACA",
                "text": "Kettle's still on out at the farm, Biribel. Your spare coat's still by the barn.",
                "crt_mode": "",
                "biribel_expr": "smile",
                "sfx": "radio_chatter",
            }
        if last in ("MISSION_6", "MISSION_7") or prog in ("m6", "m7", "m8"):
            _egg.incoming_idx += 1
            return {
                "speaker": "INTERCEPT",
                "ext": "INCOMING // KIM KIM BORDER",
                "text": "Rail yard is sealed, Y-3. Every outbound car is already logged on the manifest.",
                "crt_mode": "vostral",
                "biribel_expr": "worried",
                "sfx": "radio_static",
            }
        if last in ("MISSION_4", "MISSION_5") or prog in ("m4", "m5"):
            _egg.incoming_idx += 1
            return {
                "speaker": "MARU",
                "ext": "INCOMING // STATE RADIO",
                "text": "Curfew's live across the capital. Stay off main roads - Vasile's relay isn't clean.",
                "crt_mode": "relay7",
                "biribel_expr": "stern",
                "sfx": "radio_static",
            }
    entry = _INCOMING_ROTATION[_egg.incoming_idx % len(_INCOMING_ROTATION)]
    _egg.incoming_idx += 1
    return dict(entry)


def _start_call(entry):
    _egg.phone_open = True
    _egg.phone_mode = "call"
    _egg.phone_ringing = False
    _egg.call_entry = entry
    _egg.call_type_t = 0.0
    if entry.get("crt_mode") is not None:
        _egg.crt_mode = entry["crt_mode"]
    _egg.biribel_expr = entry.get("biribel_expr", "stern")
    sfx = entry.get("sfx")
    if sfx:
        audio.play(sfx, volume=0.45)
    _set_brief(f"LINE CONNECTED // {entry.get('ext', 'RELAY 07')}", 5200)
    _sync_menu3d()


def open_phone(answer_if_ringing=True):
    """Lift the rotary handset: answer an incoming call or open the dialpad."""
    audio.play("phone_pickup", volume=0.55)
    if _egg.phone_ringing and answer_if_ringing:
        _start_call(_pick_incoming_call())
        return
    _egg.phone_ringing = False
    _egg.phone_open = True
    _egg.phone_mode = "dial"
    _egg.dial_digits = ""
    _egg.call_entry = None
    _egg.biribel_expr = "stern"
    _set_brief("KRAPNET LINE 07 OFF HOOK - DIAL EXTENSION OR [ESC] TO HANG UP", 4800)
    _sync_menu3d()


def close_phone(quiet=False):
    """Hang up the handset and return the safehouse camera to normal."""
    if _egg.phone_open and not quiet:
        audio.play("phone_hangup", volume=0.55)
    _egg.phone_open = False
    _egg.phone_mode = "dial"
    _egg.dial_digits = ""
    _egg.call_entry = None
    _egg.biribel_expr = "stern"
    if _egg.crt_mode == "666":
        _egg.crt_mode = ""
    _sync_menu3d()


def _dial_submit():
    raw = _egg.dial_digits.strip()
    if not raw:
        _start_call(_pick_incoming_call())
        return
    code = _SECRET_ALIASES.get(raw, raw)
    entry = _SECRET_CALLS.get(code)
    if entry is None:
        audio.play("empty_click", volume=0.45)
        _start_call({
            "speaker": "SYSTEM",
            "ext": f"EXT. {raw} // NO CARRIER",
            "text": f"NO CARRIER AT EXTENSION {raw}. CHECK DESK PROPS OR BUILD LOGS.",
            "crt_mode": _egg.crt_mode,
            "biribel_expr": "stern",
            "sfx": "radio_static",
        })
        return
    _start_call(dict(entry))


def trigger_prop(name):
    """Execute the interactive effect for a clicked 3D safehouse prop."""
    now = _now_ms()
    if name == "phone":
        if _egg.phone_open:
            close_phone()
        else:
            open_phone(answer_if_ringing=True)
        return True
    if name == "lamp":
        _egg.lamp_on = not _egg.lamp_on
        audio.play("empty_click", volume=0.48)
        _set_brief("DESK LAMP: ON" if _egg.lamp_on else "DESK LAMP: OFF (LOW-LIGHT MODE)")
        _sync_menu3d()
        return True
    if name == "notebook":
        line = _NOTEBOOK_LINES[_egg.notebook_idx % len(_NOTEBOOK_LINES)]
        _egg.notebook_idx += 1
        _egg.notebook_glint_ms = now
        audio.play("type_tick", volume=0.50)
        _set_brief(line, 5200)
        _sync_menu3d()
        return True
    if name == "mug":
        line = _MUG_LINES[_egg.mug_idx % len(_MUG_LINES)]
        _egg.mug_idx += 1
        audio.play("menu_click", volume=0.28)
        _set_brief(line)
        return True
    if name == "crt":
        _egg.crt_idx = (_egg.crt_idx + 1) % len(_CRT_MODES)
        _egg.crt_mode = _CRT_MODES[_egg.crt_idx]
        audio.play("crt_thunk", volume=0.45)
        _set_brief(_CRT_LABELS.get(_egg.crt_mode, "ZARYA CRT"), 4800)
        _sync_menu3d()
        return True
    if name == "corkboard":
        line = _CORK_LINES[_egg.cork_idx % len(_CORK_LINES)]
        _egg.cork_idx += 1
        audio.play("menu_hover", volume=0.40)
        _set_brief(line, 5200)
        return True
    if name == "biribel":
        _egg.biribel_pokes += 1
        audio.play("menu_hover", volume=0.35)
        if _egg.biribel_pokes >= 5:
            _egg.biribel_pokes = 0
            _egg.biribel_turn_until_ms = now + 5500
            _egg.biribel_until_ms = 0
            _egg.biribel_expr = "closed"
            _set_brief("BIRIBEL: \"TALK TO THE PHONE IF YOU'RE BORED.\"", 4800)
        elif _egg.biribel_pokes >= 3:
            _egg.biribel_until_ms = now + 4200
            _egg.biribel_expr = "worried"
            _set_brief("BIRIBEL: \"CAREFUL WITH THAT CURSOR BEFORE ROUTE 12.\"", 4200)
        else:
            _egg.biribel_until_ms = now + 3800
            _egg.biribel_expr = "surprised" if _egg.biribel_pokes == 1 else "stern"
            _set_brief("BIRIBEL: \"EYES ON THE BOARD, OPERATOR.\"", 3800)
        _sync_menu3d()
        return True
    return False


def update(dt):
    """Advance incoming-ring cadence and call typewriter timers (3D menu only)."""
    if not _menu3d.enabled():
        if _egg.phone_ringing or _egg.phone_open or _egg.hovered_prop is not None:
            reset_session()
        return
    if dt <= 0.0:
        return
    if _egg.phone_open:
        if _egg.phone_mode == "call" and _egg.call_entry is not None:
            _egg.call_type_t += dt
        _sync_menu3d()
        return

    _egg.menu_idle_t += dt
    if not _egg.phone_ringing and _egg.menu_idle_t >= _egg.next_ring_at:
        _egg.phone_ringing = True
        _egg.phone_ring_next_t = 0.0
        _egg.phone_ring_cycles = 0
        _set_brief("INCOMING LINE [RELAY 07] - CLICK PHONE OR PRESS [P] TO ANSWER", 5500)

    if _egg.phone_ringing:
        _egg.phone_ring_next_t -= dt
        if _egg.phone_ring_next_t <= 0.0:
            if _egg.phone_ring_cycles >= 4:
                _egg.phone_ringing = False
                _egg.menu_idle_t = 0.0
                _egg.next_ring_at = 75.0
                _set_brief("MISSED CALL - LIFT HANDSET TO CHECK LINE", 3500)
            else:
                audio.play("phone_ring", volume=0.45)
                _egg.phone_ring_cycles += 1
                _egg.phone_ring_next_t = 2.6

    _sync_menu3d()


def station_override():
    """Return 'phone' when the handset is lifted so menu3d pans to the desk."""
    if not _menu3d.enabled():
        return None
    return "phone" if _egg.phone_open else None


def eyebrow_label():
    """Return the active header tag (e.g. 'KRAPNET  //  RELAY 07')."""
    code, _msg = _RELAY_STATIONS[_egg.relay_idx % len(_RELAY_STATIONS)]
    return f"KRAPNET  //  {code}"


def brief_override():
    """Return an active prop/call readout for `_draw_brief`, or None."""
    if not _menu3d.enabled():
        return None
    now = _now_ms()
    if _egg.phone_open:
        if _egg.phone_mode == "dial":
            return "LINE 07 OFF HOOK - DIAL 4-DIGIT EXT. OR PRESS [ESC]"
        if _egg.call_entry is not None:
            return f"CONNECTED // {_egg.call_entry.get('ext', 'RELAY 07')}"
    if _egg.brief_msg and now < _egg.brief_until_ms:
        return _egg.brief_msg
    if _egg.phone_ringing:
        return "INCOMING LINE [RELAY 07] - CLICK PHONE OR PRESS [P] TO ANSWER"
    if _egg.hovered_prop in _PROP_LABELS:
        return f"INSPECT: {_PROP_LABELS[_egg.hovered_prop]}"
    return None


def _prop_under(mouse_pos):
    """Return interactive prop under *mouse_pos*, keeping the left title/menu clear."""
    prop = _menu3d.prop_at(mouse_pos[0], mouse_pos[1])
    if prop == "corkboard" and mouse_pos[0] < 395:
        return None
    return prop


def update_hover(mouse_pos, blocked=False):
    """Track hovered 3D prop or HUD hotspot when not over primary menu UI."""
    if not _menu3d.enabled():
        _egg.hovered_prop = None
        return
    if blocked or _egg.phone_open:
        _egg.hovered_prop = None
        if _egg.phone_open and _PHONE_CARD_RECT.collidepoint(mouse_pos):
            note_hover()
        return
    prop = _prop_under(mouse_pos)
    if prop is None:
        if _egg.eyebrow_rect.collidepoint(mouse_pos) or _egg.build_rect.collidepoint(mouse_pos):
            note_hover()
    else:
        note_hover()
    _egg.hovered_prop = prop


def handle_event(event, mouse_pos, blocked=False):
    """Handle clicks on 3D props, HUD hotspots, and the open phone card."""
    if not _menu3d.enabled():
        return False
    if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
        return False

    if _egg.phone_open:
        for key, rect in _egg.keypad_rects.items():
            if rect.collidepoint(mouse_pos):
                if key == "CLOSE":
                    close_phone()
                elif key == "CLR":
                    audio.play("type_tick", volume=0.35)
                    _egg.dial_digits = ""
                elif key == "CALL":
                    _dial_submit()
                elif key == "DIAL":
                    audio.play("menu_click", volume=0.45)
                    _egg.phone_mode = "dial"
                    _egg.dial_digits = ""
                    _egg.call_entry = None
                elif key == "NEXT":
                    audio.play("menu_click", volume=0.45)
                    _start_call(_pick_incoming_call())
                elif key.isdigit() and len(_egg.dial_digits) < 4:
                    audio.play("type_tick", volume=0.42)
                    _egg.dial_digits += key
                return True
        if _PHONE_CARD_RECT.collidepoint(mouse_pos):
            return True
        # Clicking the phone prop itself hangs up; otherwise keep clicks outside
        # free to interact or close cleanly.
        if _menu3d.prop_at(mouse_pos[0], mouse_pos[1]) == "phone":
            close_phone()
            return True
        return False

    if blocked:
        return False

    if _egg.eyebrow_rect.collidepoint(mouse_pos):
        _egg.relay_idx = (_egg.relay_idx + 1) % len(_RELAY_STATIONS)
        code, msg = _RELAY_STATIONS[_egg.relay_idx]
        audio.play("menu_click", volume=0.38)
        _set_brief(msg or f"{code}: OPERATOR ONLINE - ALL CHANNELS CLEAR")
        return True

    if _egg.build_rect.collidepoint(mouse_pos):
        audio.play("type_tick", volume=0.42)
        _set_brief("BUILD 4471 // DIRECT PHONE EXTENSION: 4471", 4800)
        return True

    prop = _prop_under(mouse_pos)
    if prop is not None:
        return trigger_prop(prop)
    return False


def handle_keydown(event):
    """Handle phone hotkeys (`P`, `ESC`, and keypad typing while off hook)."""
    if not _menu3d.enabled():
        return False
    if _egg.phone_open:
        if event.key == pygame.K_ESCAPE or event.key == pygame.K_p:
            close_phone()
            return True
        if _egg.phone_mode == "dial":
            if event.key == pygame.K_BACKSPACE:
                audio.play("type_tick", volume=0.35)
                _egg.dial_digits = _egg.dial_digits[:-1]
                return True
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                _dial_submit()
                return True
            ch = getattr(event, "unicode", "")
            if ch and ch.isdigit() and len(_egg.dial_digits) < 4:
                audio.play("type_tick", volume=0.42)
                _egg.dial_digits += ch
                return True
            # Swallow 0-9 menu shortcut keys while the dialpad is active.
            if (pygame.K_0 <= event.key <= pygame.K_9) or (pygame.K_KP0 <= event.key <= pygame.K_KP9):
                return True
        elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
            _egg.phone_mode = "dial"
            _egg.dial_digits = ""
            _egg.call_entry = None
            audio.play("menu_click", volume=0.4)
            return True
        return False

    if event.key == pygame.K_p:
        open_phone(answer_if_ringing=True)
        return True
    return False


def register_hud_rects(eyebrow_rect=None, build_rect=None):
    """Record 2D title/footer hotspot rects from `ui/main.py`."""
    if eyebrow_rect is not None:
        _egg.eyebrow_rect = eyebrow_rect
    if build_rect is not None:
        _egg.build_rect = build_rect


def reset_session(clear_lamp=False):
    """Stop active rings/calls when leaving the Main Menu."""
    _egg.phone_ringing = False
    _egg.phone_ring_cycles = 0
    _egg.menu_idle_t = 0.0
    _egg.phone_open = False
    _egg.call_entry = None
    _egg.hovered_prop = None
    if clear_lamp:
        _egg.lamp_on = True
        _egg.crt_mode = ""
    _sync_menu3d()


def _caller_portrait(speaker):
    """Load integer-scaled (48x48) caller portrait from `spr_portraits` if present."""
    key = speaker.upper().strip()
    if key in _egg._portraits:
        return _egg._portraits[key]
    surf = None
    try:
        from core import artpack
        from ui import radio
        pkey = radio.portrait_key(speaker)
        raw = artpack.frame("spr_portraits", pkey)
        if raw is None and pkey != "unknown":
            raw = artpack.frame("spr_portraits", "unknown")
        if raw is not None:
            surf = pygame.transform.scale(raw, (raw.get_width() * 2, raw.get_height() * 2))
    except Exception:
        surf = None
    _egg._portraits[key] = surf
    return surf


def _wrap_text(text, size, max_w):
    f = kit.font(size)
    lines = []
    cur = ""
    for w in text.split(" "):
        cand = (cur + " " + w) if cur else w
        if f.size(cand)[0] > max_w and cur:
            lines.append(cur)
            cur = w
        else:
            cur = cand
    if cur:
        lines.append(cur)
    return lines or [""]


def draw_overlay(surface):
    """Draw subtle 3D prop hover brackets, incoming-call cue, and phone wire card."""
    now = _now_ms()

    # 1. Hover bracket on interactive 3D prop + incoming ring indicator on phone
    if not _egg.phone_open:
        if _egg.phone_ringing:
            pr = _menu3d.prop_rect("phone")
            pulse = ((now // 220) % 2) == 0
            bx, by = (pr.centerx, max(60, pr.y - 18)) if pr else (WIDTH - 190, 96)
            tag = pygame.Rect(0, 0, 172, 22)
            tag.center = (bx, by)
            bg = pygame.Surface(tag.size, pygame.SRCALPHA)
            bg.fill((28, 16, 8, 215))
            surface.blit(bg, tag.topleft)
            pygame.draw.rect(surface, kit.ORANGE if pulse else kit.AMBER_DIM, tag, 1)
            kit.text(surface, "INCOMING CALL [P]", tag.centerx, tag.y + 4, 10,
                     kit.AMBER if pulse else kit.TEXT, "bold", "center")

        if _egg.hovered_prop:
            hr = _menu3d.prop_rect(_egg.hovered_prop)
            if hr is not None:
                pad = hr.inflate(10, 10)
                kit.ticks(surface, pad, color=kit.AMBER, size=9, width=1)
                lbl = _PROP_LABELS.get(_egg.hovered_prop, "")
                if lbl:
                    lf = kit.font(9, "bold")
                    lw = lf.size(lbl)[0] + 12
                    lx = max(12, min(WIDTH - lw - 12, pad.centerx - lw // 2))
                    ly = max(12, pad.y - 20)
                    pill = pygame.Rect(lx, ly, lw, 17)
                    ps = pygame.Surface(pill.size, pygame.SRCALPHA)
                    ps.fill((11, 13, 17, 210))
                    surface.blit(ps, pill.topleft)
                    pygame.draw.rect(surface, kit.EDGE_HI, pill, 1)
                    kit.text(surface, lbl, pill.centerx, pill.y + 3, 9, kit.AMBER, "bold", "center")
        return

    # 2. Smoked-glass KRAPNET LINE 07 overlay card
    _egg.keypad_rects = {}
    rect = _PHONE_CARD_RECT
    sh = pygame.Surface(rect.size, pygame.SRCALPHA)
    sh.fill((0, 0, 0, 130))
    surface.blit(sh, (rect.x + 5, rect.y + 5))

    plate = pygame.Surface(rect.size, pygame.SRCALPHA)
    plate.fill((11, 13, 17, 236))
    surface.blit(plate, rect.topleft)
    pygame.draw.rect(surface, kit.EDGE_HI, rect, 1)
    pygame.draw.rect(surface, kit.ORANGE, (rect.x, rect.y, 3, rect.h))
    kit.ticks(surface, rect, color=kit.AMBER, size=9, width=1)

    # Header
    x = rect.x + 16
    kit.text(surface, "KRAPNET LINE 07", x, rect.y + 12, 11, kit.AMBER, "bold")
    status_lbl = "CONNECTED" if _egg.phone_mode == "call" else "OFF HOOK"
    kit.text(surface, status_lbl, x + 142, rect.y + 12, 10,
             kit.GOOD if _egg.phone_mode == "call" else kit.STEEL, "bold")
    close_r = pygame.Rect(rect.right - 34, rect.y + 9, 24, 20)
    pygame.draw.rect(surface, (36, 22, 18), close_r)
    pygame.draw.rect(surface, kit.BAD, close_r, 1)
    kit.text(surface, "X", close_r.centerx, close_r.y + 3, 11, kit.BAD, "bold", "center")
    _egg.keypad_rects["CLOSE"] = close_r
    pygame.draw.line(surface, kit.EDGE, (rect.x + 12, rect.y + 36), (rect.right - 12, rect.y + 36), 1)

    if _egg.phone_mode == "dial":
        # 4-digit Nixie/amber readout
        disp = pygame.Rect(x, rect.y + 48, rect.w - 32, 44)
        pygame.draw.rect(surface, (8, 10, 12), disp)
        pygame.draw.rect(surface, kit.EDGE_HI, disp, 1)
        shown = " ".join(list(_egg.dial_digits.ljust(4, "_")))
        kit.text(surface, shown, disp.centerx, disp.y + 9, 20, kit.AMBER, "bold", "center")

        # 3x4 tactile rotary dial buttons
        grid_keys = (
            "1", "2", "3",
            "4", "5", "6",
            "7", "8", "9",
            "CLR", "0", "CALL",
        )
        bw, bh, gap = 96, 42, 8
        gx0 = x + (rect.w - 32 - (bw * 3 + gap * 2)) // 2
        gy0 = rect.y + 106
        try:
            mp = get_scaled_mouse()
        except Exception:
            mp = (-1, -1)
        for idx, label in enumerate(grid_keys):
            col_i = idx % 3
            row_i = idx // 3
            br = pygame.Rect(gx0 + col_i * (bw + gap), gy0 + row_i * (bh + gap), bw, bh)
            hot = br.collidepoint(mp)
            if label == "CALL":
                fill = (52, 34, 14) if hot else (34, 24, 12)
                edge = kit.ORANGE if hot else kit.AMBER_DIM
                tcol = kit.AMBER
            elif label == "CLR":
                fill = (44, 22, 20) if hot else (26, 16, 16)
                edge = kit.BAD if hot else kit.EDGE
                tcol = kit.BAD if hot else kit.DIM
            else:
                fill = (30, 32, 36) if hot else (18, 20, 24)
                edge = kit.AMBER if hot else kit.EDGE
                tcol = kit.TEXT
            pygame.draw.rect(surface, fill, br)
            pygame.draw.rect(surface, edge, br, 1)
            kit.text(surface, label, br.centerx, br.y + 12, 13, tcol, "bold", "center")
            _egg.keypad_rects[label] = br

        kit.text(surface, "DIAL 4-DIGIT EXT. OR CLICK [CALL] FOR LINE",
                 rect.centerx, rect.bottom - 52, 9, kit.DIM, "regular", "center")
        kit.text(surface, "HINT: INSPECT DESK PROPS FOR EXTENSIONS",
                 rect.centerx, rect.bottom - 34, 9, kit.MUTED, "regular", "center")
        return

    # Connected Lore Call view
    entry = _egg.call_entry or {}
    speaker = entry.get("speaker", "UNKNOWN")
    accent = SPEAKER_COLORS.get(speaker, kit.AMBER)

    box = pygame.Rect(x, rect.y + 48, 56, 56)
    pygame.draw.rect(surface, (14, 16, 20), box)
    pygame.draw.rect(surface, accent, box, 1)
    bust = _caller_portrait(speaker)
    if bust is not None:
        surface.blit(bust, (box.x + 4, box.y + 4))
    else:
        kit.text(surface, speaker[:2], box.centerx, box.y + 16, 16, accent, "bold", "center")

    kit.text(surface, kit.fit(speaker, 14, rect.w - 104, "bold"), box.right + 12, box.y + 4,
             14, accent, "bold")
    kit.text(surface, kit.fit(entry.get("ext", ""), 10, rect.w - 104, "bold"),
             box.right + 12, box.y + 26, 10, kit.STEEL, "bold")

    # Animated signal bars
    full_text = entry.get("text", "")
    shown_n = min(len(full_text), int(_egg.call_type_t * 42.0))
    typing = shown_n < len(full_text)
    for b in range(6):
        bh = 4 + ((b * 3 + (now // 90 if typing else 0)) % 10)
        pygame.draw.rect(surface, kit.GOOD if typing else kit.AMBER_DIM,
                         (box.right + 12 + b * 7, box.bottom - bh - 2, 4, bh))

    # Typewriter body
    body_rect = pygame.Rect(x, rect.y + 118, rect.w - 32, 184)
    pygame.draw.rect(surface, (8, 10, 13), body_rect)
    pygame.draw.rect(surface, kit.EDGE, body_rect, 1)
    vis_text = full_text[:shown_n] + ("_" if typing and ((now // 200) % 2 == 0) else "")
    lines = _wrap_text(vis_text, 12, body_rect.w - 22)
    for li, ln in enumerate(lines[:6]):
        kit.text(surface, ln, body_rect.x + 11, body_rect.y + 14 + li * 24, 12, kit.TEXT)

    # Bottom actions: DIALPAD / NEXT CALL / HANG UP
    btn_y = rect.bottom - 52
    btn_specs = (("DIAL", "DIALPAD", 96), ("NEXT", "NEXT LINE", 104), ("CLOSE", "HANG UP", 94))
    bx = x
    for key, label, bw in btn_specs:
        br = pygame.Rect(bx, btn_y, bw, 32)
        pygame.draw.rect(surface, (28, 22, 16) if key != "CLOSE" else (36, 20, 18), br)
        pygame.draw.rect(surface, kit.AMBER_DIM if key != "CLOSE" else kit.BAD, br, 1)
        kit.text(surface, label, br.centerx, br.y + 9, 10,
                 kit.AMBER if key != "CLOSE" else kit.BAD, "bold", "center")
        _egg.keypad_rects[key] = br
        bx += bw + 8
