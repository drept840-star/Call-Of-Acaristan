"""KRAPNET Live Server Monitor (real LAN + master relay servers only).

No fictional server lists, fake NPC DMs, or simulated chat bots: the monitor
displays only real LAN rooms (UDP 27018) and real servers published by a live
KRAPNET master relay, framed inside a physical ZARYA-86 tactical monitor
floating over ``menu3d``'s 3D Arena Staging Bay.
"""
import os
import sys
import pygame
from core import profile_store
from core.config import (
    C_ORANGE, C_TERMINAL, C_WHITE, HEIGHT, WIDTH, audio, font_btn,
    font_speaker, font_terminal, font_terminal_small, get_scaled_mouse, screen,
)
from core.state import STATE
from engine.core import now_ms as _now_ms  # RPE6 B-001 timebase
from engine.text import T as _T  # RPE6 Phase 4 text table
from missions import arena as AR
from net import discovery as _disc
from ui import multiplayer_style as _mp_style
from ui.main import draw_menu_background
from ui.system import server_back_btn, _server_title_font
from ui.widgets import clipboard_text

# Authoritative live server list: [(name, cur, max_p, ping), ...].
# Always starts empty — populated exclusively by real LAN rooms and/or a
# connected KRAPNET master relay.
server_list = []
_server_entries = []  # parallel metadata dicts for each row in server_list

# Kept as empty compatibility symbols for legacy imports / checks.
SERVER_RULES = {}
SERVER_REGIONS = ["LOCAL LAN", "KRAPNET RELAY"]
KICK_MESSAGES_BY_SERVER = {}
KICK_MESSAGES = ["Connection refused by remote host."]
CHAT_POOL = []
CONNECTIONS = []

# DM / tab state (CONNECTIONS tab retired from live UI; kept for compatibility)
_dm_open_user = None
_dm_history = {}
_dm_input = ""
_dm_response_delay = 0
_dm_pending_reply = None
_dm_scroll_offset = 0
_mp_tab = "SERVERS"

servers_tab_rect = pygame.Rect(0, 0, 152, 28)
connections_tab_rect = pygame.Rect(0, 0, 0, 0)
outfitter_btn_rect = pygame.Rect(0, 0, 118, 28)

# ── Monitor viewport geometry (leaves peripheral 3D safehouse visible) ───
SERVER_PANEL_W = 900
SERVER_PANEL_H = 590
SERVER_PANEL_X = (WIDTH - SERVER_PANEL_W) // 2
SERVER_PANEL_Y = (HEIGHT - SERVER_PANEL_H) // 2

SERVER_HEADER_Y = SERVER_PANEL_Y + 20
SERVER_SUBTITLE_Y = SERVER_PANEL_Y + 74
SERVER_CONNECT_Y = max(
    SERVER_PANEL_Y + 98,
    SERVER_SUBTITLE_Y + font_terminal_small.get_height() + 8,
)
SERVER_TAB_Y = SERVER_CONNECT_Y + 36
SERVER_DIVIDER_Y = SERVER_TAB_Y + 34

SERVER_ROW_X = SERVER_PANEL_X + 26
SERVER_ROW_W = 548
SERVER_LIST_TOP = max(SERVER_PANEL_Y + 202, SERVER_DIVIDER_Y + 36)
SERVER_FOOTER_TOP = SERVER_PANEL_Y + SERVER_PANEL_H - 64
SERVER_BACK_Y = SERVER_FOOTER_TOP + 14
SERVER_LIST_LIMIT = SERVER_FOOTER_TOP - 20

SERVER_ROW_LEAD = 24
SERVER_ROW_H_SINGLE = 50
SERVER_ROW_H_DOUBLE = 66
SERVER_ROW_GAP = 6
SERVER_VISIBLE_ROWS = 5
SERVER_NAME_MAX_W = 282
SERVER_BADGE_W = 76

SERVER_STATUS_X = SERVER_ROW_X + 302
SERVER_PLAYERS_X = SERVER_ROW_X + 390
SERVER_PING_X = SERVER_ROW_X + 468

CHAT_PANEL_X = SERVER_ROW_X + SERVER_ROW_W + 20
CHAT_PANEL_Y = SERVER_LIST_TOP - 22
CHAT_PANEL_W = (SERVER_PANEL_X + SERVER_PANEL_W - 26) - CHAT_PANEL_X
CHAT_PANEL_H = SERVER_LIST_LIMIT - CHAT_PANEL_Y

CONTACTS_X = SERVER_PANEL_X + 26
CONTACTS_Y = SERVER_LIST_TOP - 4
CONTACTS_W = 380
CONNECTIONS_ROW_H = 40

_chat_messages = []
_chat_next_spawn = 0
_server_animation_timer = 0
_refresh_active = False
_refresh_progress = 0.0
_scroll_offset = 0

refresh_btn_rect = pygame.Rect(SERVER_PANEL_X + SERVER_PANEL_W - 108, SERVER_CONNECT_Y, 82, 26)
kick_dismiss_btn_rect = pygame.Rect(0, 0, 160, 30)

# Real LAN room scanner (non-blocking UDP 27018)
_lan_scanner = None
_hover_state = {"slide": {}, "last": None, "ms": -1}


def _server_status(cur, max_p, ping):
    if cur >= max_p:
        return "FULL", (220, 120, 45)
    if ping >= 180:
        return "HIGH PING", (220, 80, 70)
    return "OPEN", _mp_style.GREEN


def _fit_text(text, font, max_width):
    if font.size(text)[0] <= max_width:
        return text
    ellipsis = "..."
    while text and font.size(text + ellipsis)[0] > max_width:
        text = text[:-1]
    return text + ellipsis


def _ensure_lan_scanner():
    global _lan_scanner
    if _lan_scanner is None:
        _lan_scanner = _disc.shared_lan_scanner()
        _lan_scanner.probe(force=True)
    return _lan_scanner


def lan_scanner_stop():
    global _lan_scanner
    _disc.close_shared_lan_scanner()
    _lan_scanner = None
    # Drop any cached LAN rows immediately so they cannot flash on re-entry.
    if _server_entries:
        kept = [(r, m) for r, m in zip(server_list, _server_entries)
                if m.get("source") != "LAN"]
        server_list[:] = [r for r, _ in kept]
        _server_entries[:] = [m for _, m in kept]


def lan_scanner_resume_and_probe():
    """Flush stale OS UDP backlog after leaving MatchScreen and re-probe fast."""
    global _lan_scanner
    _lan_scanner = _disc.shared_lan_scanner()
    _lan_scanner.flush_and_probe(clear_rooms=True)
    _sync_relay_into_server_list()


def selected_server_join_addr(idx):
    """Return a real join address (host:port@token) for server row *idx*, or ''."""
    if 0 <= idx < len(_server_entries):
        return _server_entries[idx].get("join_addr", "") or ""
    return ""


def update_server_browser_animation():
    """Called once per frame while on the multiplayer screen."""
    global _server_animation_timer, _refresh_active, _refresh_progress
    _sync_relay_into_server_list()
    _server_animation_timer += 1
    if _refresh_active:
        _refresh_progress += 0.09
        if _refresh_progress >= 1.0:
            _refresh_active = False
            _refresh_progress = 0.0
    for m in _chat_messages:
        m["age"] += 1


def switch_mp_tab(tab):
    global _mp_tab
    _mp_tab = "SERVERS"
    _mp_style.play_ui_sfx("menu_click", 0.30)


def open_dm(user_idx):
    global _dm_open_user
    _dm_open_user = None


def close_dm():
    global _dm_open_user, _dm_input
    _dm_open_user = None
    _dm_input = ""


def send_dm_message():
    return None


def update_dm_state():
    return None


def draw_connections_panel():
    """Retired fake contacts tab — kept safe for any legacy caller."""
    return None


def scroll_server_list(direction):
    global _scroll_offset
    max_offset = max(0, len(server_list) - SERVER_VISIBLE_ROWS)
    _scroll_offset = max(0, min(max_offset, _scroll_offset + direction))


def scroll_dm_list(direction):
    global _dm_scroll_offset
    _dm_scroll_offset = 0


# ── KRAPNET relay (real backend) ──────────────────────────────────
_relay_client = None
_relay_status = "offline"
_relay_error = ""
_relay_rules = {}
_relay_host = "127.0.0.1"
_relay_port = 27015
_relay_nick = "operator"
_chat_input = ""
_CHAT_MAX_INPUT = 180
_P_DEFAULT_PORT = 27015

# ── Direct relay connect bar ──────────────────────────────────────
_connect_input = ""
_CONNECT_MAX_INPUT = 60
_connect_rect = pygame.Rect(0, 0, 300, 26)
_connect_btn_rect = pygame.Rect(0, 0, 92, 26)
_connect_focused = False
_connect_msg = ""
_connect_msg_age = 0
_relay_optional = True


def connect_bar_take_focus():
    global _connect_focused
    _connect_focused = True


def connect_bar_click(mouse_pos):
    global _connect_focused
    if _connect_btn_rect.collidepoint(mouse_pos):
        return do_direct_connect()
    if _connect_rect.collidepoint(mouse_pos):
        _connect_focused = True
        return True
    _connect_focused = False
    return False


def do_direct_connect():
    global _connect_msg, _connect_msg_age, _connect_focused
    _connect_focused = False
    ok, message = relay_connect_to(_connect_input)
    if ok:
        _connect_msg = "connecting to %s" % message
        _mp_style.play_ui_sfx("menu_click", 0.32)
    else:
        _connect_msg = message
    _connect_msg_age = 0
    return ok


def direct_connect_key(event):
    global _connect_input, _connect_focused
    if not _connect_focused:
        return False
    if event.key == pygame.K_RETURN or event.key == pygame.K_KP_ENTER:
        return do_direct_connect()
    if event.key == pygame.K_BACKSPACE:
        _connect_input = _connect_input[:-1]
        return True
    if event.key == pygame.K_ESCAPE:
        _connect_focused = False
        return True
    if event.key == pygame.K_v and (
            event.mod & (pygame.KMOD_CTRL | pygame.KMOD_META)):
        paste = clipboard_text(_CONNECT_MAX_INPUT - len(_connect_input))
        if paste:
            _connect_input += paste
        return True
    if getattr(event, "unicode", "") and event.unicode.isprintable():
        if len(_connect_input) < _CONNECT_MAX_INPUT:
            _connect_input += event.unicode
        return True
    return False


def direct_connect_tick():
    global _connect_msg_age
    _connect_msg_age += 1


def relay_host():
    host = os.environ.get("ACA_MP_HOST", _relay_host)
    try:
        port = int(os.environ.get("ACA_MP_PORT", _relay_port))
    except ValueError:
        port = _relay_port
    return host, port


def relay_start(nick=None, host=None, port=None, discover=True):
    """Start (or restart) the relay client + non-blocking LAN room scanner."""
    global _relay_client, _relay_nick, _relay_host, _relay_port
    from net.client import MPRelayClient, register_chat_sink

    if nick:
        _relay_nick = nick
    h, p = relay_host()
    if host is not None:
        h = host
    if port is not None:
        p = port
    _relay_host, _relay_port = h, p

    scanner = _ensure_lan_scanner()
    scanner.flush_and_probe(clear_rooms=False)

    use_discover = bool(
        discover and host is None
        and "ACA_MP_HOST" not in os.environ
        and "ACA_MP_PORT" not in os.environ
    )
    if _relay_client is not None:
        _relay_client.set_target(h, p, discover=use_discover)
        return True

    register_chat_sink(_on_relay_chat)
    _relay_client = MPRelayClient(host=h, port=p, nickname=_relay_nick,
                                  chat_enabled=True, discover=use_discover)
    _relay_client.start()
    _relay_client.request_connect()
    return True


def relay_send_chat_line():
    global _chat_input
    text = _chat_input.strip()
    if not text:
        return False
    if not relay_send_chat(text):
        return False
    _chat_input = ""
    return True


def relay_chat_key(event):
    global _chat_input
    if not relay_is_live():
        return False
    if event.key == pygame.K_RETURN or event.key == pygame.K_KP_ENTER:
        relay_send_chat_line()
        return True
    if event.key == pygame.K_BACKSPACE:
        _chat_input = _chat_input[:-1]
        return True
    if event.key == pygame.K_v and (
            event.mod & (pygame.KMOD_CTRL | pygame.KMOD_META)):
        paste = clipboard_text(_CHAT_MAX_INPUT - len(_chat_input))
        if paste:
            _chat_input += paste
        return True
    if getattr(event, "unicode", "") and event.unicode.isprintable():
        if len(_chat_input) < _CHAT_MAX_INPUT:
            _chat_input += event.unicode
        return True
    return False


def relay_connect_to(address, nick=None, timeout_note=True):
    if not isinstance(address, str):
        return (False, "bad address")
    text = address.strip()
    if not text:
        return (False, "enter an address")
    if ":" in text:
        host, _sep, port_text = text.rpartition(":")
        try:
            port = int(port_text)
        except ValueError:
            return (False, "port must be a number")
        if not (1 <= port <= 65535):
            return (False, "port out of range")
    else:
        host, port = text, _P_DEFAULT_PORT
    host = host.strip()
    if not host:
        return (False, "missing host")
    if any(c.isspace() or c in "/\\?#" for c in host):
        return (False, "address looks malformed")
    relay_start(nick=nick, host=host, port=port, discover=False)
    return (True, "%s:%d" % (host, port))


def relay_stop():
    global _relay_client, _relay_status, _relay_error
    if _relay_client is not None:
        _relay_client.stop()
        _relay_client = None
    lan_scanner_stop()
    _relay_status = "offline"
    _relay_error = ""
    server_list[:] = []
    _server_entries[:] = []
    _set_fixedstep(False)


def _set_fixedstep(on):
    try:
        from core import fixedstep
        fixedstep.set_enabled(bool(on))
    except Exception:
        pass


def relay_send_chat(text):
    if _relay_client is None:
        return False
    return _relay_client.send_chat(text)


def relay_refresh(clear_lan=False):
    scanner = _ensure_lan_scanner()
    if clear_lan:
        scanner.flush_and_probe(clear_rooms=True)
    else:
        scanner.probe(force=True)
        scanner.poll()
    if _relay_client is None:
        return False
    _relay_client.refresh()
    return True


def _on_relay_chat(msg):
    text = msg.get("text")
    user = msg.get("user")
    if not isinstance(text, str) or not isinstance(user, str):
        return
    color = msg.get("color")
    if not (isinstance(color, (list, tuple)) and len(color) == 3):
        color = (180, 180, 180)
    try:
        color = tuple(max(0, min(255, int(c))) for c in color)
    except (TypeError, ValueError):
        color = (180, 180, 180)
    _chat_messages.append({
        "user": user[:32],
        "text": text[:200],
        "color": color,
        "age": 0,
    })
    if len(_chat_messages) > 50:
        del _chat_messages[:-50]


def relay_status():
    return _relay_status, _relay_error


def relay_is_live():
    return _relay_status == "online" and bool(_relay_client)


def _sync_relay_into_server_list():
    """Merge live KRAPNET relay servers + real LAN rooms into ``server_list``."""
    global _relay_status, _relay_error, _relay_rules, _scroll_offset, _relay_host, _relay_port

    relay_rows = []
    relay_meta = []
    if _relay_client is None:
        _relay_status = "offline"
    else:
        _relay_host, _relay_port = _relay_client.target()
        status, error, servers, _nick = _relay_client.state()
        _was_live = (_relay_status == "online")
        _relay_status = status
        _relay_error = error

        for note in _relay_client.take_notes():
            if not note:
                continue
            _chat_messages.append({
                "user": "SYSTEM", "text": note, "color": (240, 200, 110),
                "age": 0,
            })
            if len(_chat_messages) > 50:
                del _chat_messages[:-50]

        if status == "online" and not _was_live:
            _set_fixedstep(True)
        elif status != "online" and _was_live:
            _set_fixedstep(False)

        if status == "online":
            _relay_rules = {}
            for (name, cur, mx, ping, lines) in servers:
                relay_rows.append((name, cur, mx, ping))
                if lines:
                    _relay_rules[name] = list(lines)
                relay_meta.append({
                    "source": "RELAY",
                    "name": name,
                    "map": "",
                    "mode": "ONLINE",
                    "cur": cur,
                    "max": mx,
                    "ping": ping,
                    "join_addr": "",
                    "rules": list(lines) if lines else [],
                })

    # Real LAN rooms discovered on UDP 27018
    lan_rows = []
    lan_meta = []
    if _lan_scanner is not None:
        block_self = bool(getattr(sys, "frozen", False))
        for rm in _lan_scanner.rooms(ignore_local=block_self):
            lan_rows.append((rm["name"], rm["cur"], rm["max"], rm["ping"]))
            lan_meta.append({
                "source": "LAN",
                "name": rm["name"],
                "map": rm["map"],
                "mode": rm["mode"],
                "cur": rm["cur"],
                "max": rm["max"],
                "ping": rm["ping"],
                "join_addr": rm["join_addr"],
                "rules": [
                    "SOURCE:    LOCAL AREA NETWORK (%s:%d)" % (rm["ip"], rm["port"]),
                    "THEATRE:   %s" % _mp_style.map_title(rm["map"]),
                    "MODE:      %s" % rm["mode"],
                    "HOST:      %s" % rm["host"],
                    "ACTION:    Click row to join directly.",
                ],
            })

    combined_rows = lan_rows + relay_rows
    combined_meta = lan_meta + relay_meta
    server_list[:] = combined_rows
    _server_entries[:] = combined_meta
    max_off = max(0, len(server_list) - SERVER_VISIBLE_ROWS)
    if _scroll_offset > max_off:
        _scroll_offset = max_off


def server_rules_for(name):
    rules = _relay_rules.get(name)
    if rules:
        return rules
    for entry in _server_entries:
        if entry.get("name") == name and entry.get("rules"):
            return entry["rules"]
    return SERVER_RULES.get(name)


def trigger_server_refresh():
    global _refresh_active, _refresh_progress
    _mp_style.play_ui_sfx("menu_click", 0.35)
    relay_refresh(clear_lan=True)
    _refresh_active = True
    _refresh_progress = 0.0


def get_kick_message_for_server(server_name):
    return KICK_MESSAGES[0]


def _wrap_server_name(name, font, max_width, max_lines=2):
    if font.size(name)[0] <= max_width:
        return [name]
    words = name.split(" ")
    if len(words) > 1:
        best_split = 1
        for i in range(1, len(words)):
            if font.size(" ".join(words[:i]))[0] <= max_width:
                best_split = i
            else:
                break
        line1 = " ".join(words[:best_split])
        line2 = _fit_text(" ".join(words[best_split:]), font, max_width)
        return [line1, line2]
    return [_fit_text(name, font, max_width)]


def server_row_layouts(scroll_offset=None):
    """Row geometry shared by ``draw_server_browser`` and click hit-testing."""
    if scroll_offset is None:
        scroll_offset = _scroll_offset
    layouts = []
    cur_y = SERVER_LIST_TOP
    f = _mp_style.mono_font(13, "semibold")
    for vi in range(SERVER_VISIBLE_ROWS):
        i = vi + scroll_offset
        if i >= len(server_list):
            break
        name = server_list[i][0]
        name_lines = _wrap_server_name(name, f, SERVER_NAME_MAX_W)
        row_h = SERVER_ROW_H_DOUBLE if len(name_lines) > 1 else SERVER_ROW_H_SINGLE
        if cur_y + row_h > SERVER_LIST_LIMIT:
            break
        layouts.append((i, name_lines, row_h, cur_y))
        cur_y += row_h + SERVER_ROW_GAP
    return layouts


def server_region(idx):
    """Real source label for a server row (LAN or KRAPNET RELAY)."""
    if 0 <= idx < len(_server_entries):
        src = _server_entries[idx].get("source", "RELAY")
        return "LOCAL AREA NETWORK" if src == "LAN" else ("KRAPNET RELAY (%s)" % _relay_host)
    return "KRAPNET RELAY"


def enter_arena_rect():
    return pygame.Rect(SERVER_PANEL_X + SERVER_PANEL_W - 264, SERVER_PANEL_Y + 24, 238, 44)


def enter_arena_hit(mouse_pos):
    return enter_arena_rect().collidepoint(mouse_pos)


def enter_arena_click(mouse_pos):
    return enter_arena_hit(mouse_pos)


class _BrowserUiProxy(object):
    """Tiny holder so ``multiplayer_style.hover_slide`` animates browser buttons."""

    def __init__(self):
        self._hover_slide = {}
        self._last_hover_key = None
        self._ui_last_ms = -1


_UI_PROXY = _BrowserUiProxy()


def _draw_status_badge(text, color, x, y, w=76):
    r = pygame.Rect(x, y, w, 22)
    _mp_style.glass_panel(screen, r, alpha=208, rgb=(10, 14, 18), left_bar=color)
    lbl = _mp_style.mono_font(9, "bold").render(text, True, color)
    screen.blit(lbl, (r.centerx - lbl.get_width() // 2 + 1,
                      r.centery - lbl.get_height() // 2))


# Compatibility aliases still re-exported by ``ui/__init__.py``.
_draw_server_badge = _draw_status_badge


def _status_color(status):
    """Legacy presence colour for the retired contacts tab."""
    if "Online" in status or status == "always":
        return (80, 220, 100)
    if "Away" in status or "Meeting" in status:
        return (220, 180, 60)
    return (140, 140, 140)


_server_shade = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
_server_shade.fill((0, 0, 0, 115))
_server_panel = pygame.Surface((SERVER_PANEL_W, SERVER_PANEL_H), pygame.SRCALPHA)
_server_panel.fill((11, 11, 12, 236))


def _arena_font():
    """Cached button font (legacy symbol)."""
    return _mp_style.mono_font(13)


def draw_server_browser(selected_idx, connecting, kicked_msg, connect_progress=0.0):
    """Render the real-only KRAPNET monitor floating over ``menu3d``."""
    dt = _mp_style._step_hover_clock(_UI_PROXY)
    mouse_pos = get_scaled_mouse()
    panel = pygame.Rect(SERVER_PANEL_X, SERVER_PANEL_Y, SERVER_PANEL_W, SERVER_PANEL_H)

    _rel_st, _rel_err = relay_status()
    _relay_live = (_rel_st == "online")
    lan_count = sum(1 for e in _server_entries if e.get("source") == "LAN")
    total_count = len(server_list)

    if _relay_live:
        link_col = _mp_style.GREEN
        link_lbl = "RELAY ONLINE  ·  %d LIVE" % total_count
    elif lan_count > 0:
        link_col = _mp_style.GREEN
        link_lbl = "LAN SIGNAL  ·  %d LOCAL" % lan_count
    elif _rel_st == "connecting":
        link_col = _mp_style.ACCENT
        link_lbl = "PROBING RELAY..."
    else:
        link_col = _mp_style.CYAN
        link_lbl = "LAN SCAN ACTIVE  ·  RELAY STANDBY"

    # Physical ZARYA-86 monitor housing over the live 3D safehouse (do NOT wipe
    # the 3D background with kit.backdrop!).
    _mp_style.browser_shell(screen, panel, status_col=link_col, link_label=link_lbl)

    # ── Subtitle: honest live telemetry ──
    if _relay_live:
        _sub_text = "RELAY %s:%d  ·  %d REAL SERVER%s  ·  LAN UDP 27018 ACTIVE" % (
            _relay_host, _relay_port, total_count, "" if total_count == 1 else "S")
        _sub_col = _mp_style.CYAN
    elif _rel_st == "connecting":
        _sub_text = "PROBING RELAY %s:%d  ·  LAN SCANNER ACTIVE (%d LOCAL)" % (
            _relay_host, _relay_port, lan_count)
        _sub_col = _mp_style.ACCENT
    else:
        err_note = _rel_err or "no master configured"
        _sub_text = "LAN SCAN ACTIVE (%d LOCAL)  ·  RELAY OFFLINE (%s)" % (lan_count, err_note)
        _sub_col = _mp_style.DIM

    sub_f = _mp_style.mono_font(10)
    sub_shown = _fit_text(_sub_text, sub_f, SERVER_PANEL_W - 310)
    screen.blit(sub_f.render(sub_shown, True, _sub_col), (SERVER_PANEL_X + 26, SERVER_SUBTITLE_Y))

    # ── Primary CTA: HOST / JOIN OPERATION (Oswald amber button inside header) ──
    _arena_rect = enter_arena_rect()
    _mp_style._glass_cta(
        _UI_PROXY, screen, _arena_rect, _T("mp.arena_host_join"),
        primary=True, accent=_mp_style.ACCENT, key="mp_enter_arena", dt=dt,
    )

    # ── Relay direct-connect bar + REFRESH button ──
    _bar_y = SERVER_CONNECT_Y
    refresh_btn_rect.x = SERVER_PANEL_X + SERVER_PANEL_W - 26 - refresh_btn_rect.w
    refresh_btn_rect.y = _bar_y
    _connect_btn_rect.w = 88
    _connect_btn_rect.h = 26
    _connect_btn_rect.x = refresh_btn_rect.x - 8 - _connect_btn_rect.w
    _connect_btn_rect.y = _bar_y
    _connect_rect.x = SERVER_PANEL_X + 26
    _connect_rect.w = _connect_btn_rect.x - 8 - _connect_rect.x
    _connect_rect.h = 26
    _connect_rect.y = _bar_y

    _mp_style.glass_panel(
        screen, _connect_rect, alpha=214,
        rgb=(14, 18, 24) if _connect_focused else (10, 12, 16),
        left_bar=_mp_style.CYAN if _connect_focused else (70, 62, 50),
    )
    if _connect_focused:
        pygame.draw.rect(screen, _mp_style.CYAN, _connect_rect, 1)
    cf = _mp_style.mono_font(11)
    _hint = "relay host:port (optional master server)" if not _connect_input else _connect_input
    _hint_col = _mp_style.MUTED if not _connect_input else _mp_style.TEXT
    _fit = _fit_text(_hint, cf, _connect_rect.w - 18)
    _caret = "_" if (_connect_focused and (_now_ms() // 400) % 2) else ""
    cs = cf.render(_fit + _caret, True, _hint_col)
    screen.blit(cs, (_connect_rect.x + 10, _connect_rect.centery - cs.get_height() // 2))

    # CONNECT button
    c_hov = _connect_btn_rect.collidepoint(mouse_pos)
    c_dx = _mp_style.hover_slide(_UI_PROXY, "mp_conn_btn", c_hov, dt, max_px=2.0)
    cdr = _connect_btn_rect.move(c_dx, 0)
    _mp_style.glass_panel(
        screen, cdr, alpha=214 if c_hov else 184,
        rgb=_mp_style.GLASS_HI if c_hov else _mp_style.GLASS_RGB,
        left_bar=_mp_style.ACCENT if c_hov else (120, 86, 42),
    )
    clbl = _mp_style.mono_font(10, "bold").render(
        _T("mp.connect"), True, _mp_style.ACCENT if c_hov else _mp_style.TEXT)
    screen.blit(clbl, (cdr.centerx - clbl.get_width() // 2, cdr.centery - clbl.get_height() // 2))

    # REFRESH / SCAN button
    r_hov = refresh_btn_rect.collidepoint(mouse_pos)
    r_dx = _mp_style.hover_slide(_UI_PROXY, "mp_ref_btn", r_hov, dt, max_px=2.0)
    rdr = refresh_btn_rect.move(r_dx, 0)
    _mp_style.glass_panel(
        screen, rdr, alpha=214 if r_hov else 184,
        rgb=_mp_style.GLASS_HI if r_hov else _mp_style.GLASS_RGB,
        left_bar=_mp_style.CYAN if (_refresh_active or r_hov) else (62, 82, 92),
    )
    if _refresh_active:
        fw = int(rdr.w * _refresh_progress)
        pygame.draw.rect(screen, (60, 120, 140), (rdr.x, rdr.bottom - 2, fw, 2))
        rt = _mp_style.mono_font(10, "bold").render(_T("mp.scanning"), True, _mp_style.CYAN)
    else:
        rt = _mp_style.mono_font(10, "bold").render(
            _T("mp.refresh"), True, _mp_style.CYAN if r_hov else _mp_style.DIM)
    screen.blit(rt, (rdr.centerx - rt.get_width() // 2, rdr.centery - rt.get_height() // 2))

    # Transient connect feedback line
    if _connect_msg and _connect_msg_age < 240:
        _ma = max(0, min(255, (240 - _connect_msg_age) * 4))
        _mcol = _mp_style.GREEN if _connect_msg.startswith("connecting") else _mp_style.ACCENT
        _msurf = _mp_style.mono_font(10).render(
            _fit_text(_connect_msg, _mp_style.mono_font(10), 460), True, _mcol)
        _msurf.set_alpha(_ma)
        screen.blit(_msurf, (_connect_rect.x + 170, SERVER_TAB_Y + 7))

    # ── Active Filter Strip + Outfitter + Wallet ──
    servers_tab_rect.x = SERVER_PANEL_X + 26
    servers_tab_rect.y = SERVER_TAB_Y
    servers_tab_rect.w = 152
    connections_tab_rect.update(0, 0, 0, 0)

    _mp_style.glass_panel(screen, servers_tab_rect, alpha=214,
                          rgb=_mp_style.GLASS_SEL, left_bar=_mp_style.ACCENT)
    pygame.draw.rect(screen, _mp_style.ACCENT,
                     (servers_tab_rect.x, servers_tab_rect.bottom - 2, servers_tab_rect.w, 2))
    st_lbl = _mp_style.mono_font(10, "bold").render(
        "LIVE SERVERS  (%d)" % total_count, True, _mp_style.ACCENT)
    screen.blit(st_lbl, (servers_tab_rect.centerx - st_lbl.get_width() // 2 + 1,
                         servers_tab_rect.centery - st_lbl.get_height() // 2))

    # OUTFITTER + Acaribucks wallet on the right of the tab row
    outfitter_btn_rect.x = SERVER_PANEL_X + SERVER_PANEL_W - 26 - outfitter_btn_rect.w
    outfitter_btn_rect.y = SERVER_TAB_Y
    out_hov = outfitter_btn_rect.collidepoint(mouse_pos)
    out_dx = _mp_style.hover_slide(_UI_PROXY, "mp_outfitter", out_hov, dt, max_px=2.5)
    odr = outfitter_btn_rect.move(out_dx, 0)
    _mp_style.glass_panel(
        screen, odr, alpha=214 if out_hov else 186,
        rgb=_mp_style.GLASS_SEL if out_hov else _mp_style.GLASS_RGB,
        left_bar=_mp_style.ACCENT if out_hov else (112, 82, 42),
    )
    olbl = _mp_style.mono_font(10, "bold").render(
        _T("mp.outfitter"), True, _mp_style.ACCENT if out_hov else _mp_style.TEXT)
    screen.blit(olbl, (odr.centerx - olbl.get_width() // 2, odr.centery - olbl.get_height() // 2))

    _balance = profile_store.balance()
    _bt = _mp_style.mono_font(11, "semibold").render(
        "%s ACARIBUCKS" % "{:,}".format(_balance), True,
        _mp_style.ACCENT if _balance else _mp_style.MUTED)
    screen.blit(_bt, (outfitter_btn_rect.x - _bt.get_width() - 14,
                      outfitter_btn_rect.centery - _bt.get_height() // 2))

    pygame.draw.line(screen, (48, 56, 66),
                     (SERVER_PANEL_X + 26, SERVER_DIVIDER_Y),
                     (SERVER_PANEL_X + SERVER_PANEL_W - 26, SERVER_DIVIDER_Y), 1)

    # ── Left Column: Real Server List OR Honest Quiet-Frequency State ──
    header_y = SERVER_LIST_TOP - 22
    hf = _mp_style.mono_font(10, "bold")
    for label, hx in (("OPERATION / SERVER", SERVER_ROW_X + 12),
                      ("STATUS", SERVER_STATUS_X + 4),
                      ("SEATS", SERVER_PLAYERS_X),
                      ("PING", SERVER_PING_X)):
        screen.blit(hf.render(label, True, _mp_style.MUTED), (hx, header_y))

    hovered_server_idx = -1
    row_layouts = server_row_layouts()
    visible_count = len(row_layouts)
    list_bottom = SERVER_LIST_TOP + sum(rh + SERVER_ROW_GAP for _, _, rh, _ in row_layouts)

    if row_layouts:
        name_f = _mp_style.mono_font(13, "semibold")
        val_f = _mp_style.mono_font(13, "bold")
        sub_f = _mp_style.mono_font(9)
        for i, name_lines, row_h, ry in row_layouts:
            name, cur, max_p, ping = server_list[i]
            entry = _server_entries[i] if i < len(_server_entries) else {}
            src = entry.get("source", "RELAY")
            row_rect = pygame.Rect(SERVER_ROW_X, ry, SERVER_ROW_W, row_h - 4)
            hover = row_rect.collidepoint(mouse_pos) and not _refresh_active and not connecting and not kicked_msg
            if hover:
                hovered_server_idx = i
            dx = _mp_style.hover_slide(_UI_PROXY, "srv_%d" % i, hover, dt, max_px=3.5)
            dr = row_rect.move(dx, 0)

            status, status_color = _server_status(cur, max_p, ping)
            is_sel = (i == selected_idx)
            _mp_style.glass_panel(
                screen, dr,
                alpha=216 if (is_sel or hover) else 178,
                rgb=_mp_style.GLASS_SEL if is_sel else (_mp_style.GLASS_HI if hover else _mp_style.GLASS_RGB),
                left_bar=_mp_style.ACCENT if (is_sel or hover) else (
                    _mp_style.GREEN if src == "LAN" else _mp_style.CYAN),
            )
            name_col = C_WHITE if (hover or is_sel) else _mp_style.TEXT
            name_top = dr.y + (dr.h - len(name_lines) * SERVER_ROW_LEAD) // 2
            for li, line in enumerate(name_lines):
                screen.blit(name_f.render(line, True, name_col),
                            (dr.x + 12, name_top + li * SERVER_ROW_LEAD))
            if len(name_lines) == 1:
                tag_txt = ("LAN DIRECT  ·  %s" % _mp_style.map_title(entry.get("map", "yard"))
                           if src == "LAN" else "KRAPNET RELAY")
                screen.blit(sub_f.render(tag_txt, True,
                                         _mp_style.GREEN if src == "LAN" else _mp_style.MUTED),
                            (dr.x + 12, dr.bottom - 15))

            _draw_status_badge(status, status_color, SERVER_STATUS_X + dx,
                               dr.centery - 11, SERVER_BADGE_W)
            pc = val_f.render(_T("mp.cur_02d_max_p_02d", cur=cur, max_p=max_p), True,
                              _mp_style.ACCENT if cur >= max_p else _mp_style.TEXT)
            screen.blit(pc, (SERVER_PLAYERS_X + dx, dr.centery - pc.get_height() // 2))

            ping_c = (_mp_style.GREEN if ping < 60
                      else (_mp_style.ACCENT if ping < 150 else _mp_style.BAD))
            pt = val_f.render(_T("mp.ping_ms", ping=ping), True, ping_c)
            screen.blit(pt, (SERVER_PING_X + dx, dr.y + 8))
            bar_x = SERVER_PING_X + dx
            bar_y = dr.bottom - 10
            pygame.draw.rect(screen, (24, 28, 34), (bar_x, bar_y, 48, 3))
            fill_w = max(6, min(48, int(48 * (1.0 - min(ping, 240) / 240.0))))
            pygame.draw.rect(screen, ping_c, (bar_x, bar_y, fill_w, 3))

        if len(server_list) > visible_count:
            sb_x = SERVER_ROW_X + SERVER_ROW_W + 6
            sb_y = SERVER_LIST_TOP
            sb_h = max(24, list_bottom - SERVER_LIST_TOP - SERVER_ROW_GAP)
            pygame.draw.rect(screen, (16, 18, 22), (sb_x, sb_y, 4, sb_h))
            thumb_h = max(20, int(sb_h * (visible_count / float(len(server_list)))))
            max_scroll = max(1, len(server_list) - visible_count)
            thumb_y = sb_y + int((sb_h - thumb_h) * (_scroll_offset / float(max_scroll)))
            pygame.draw.rect(screen, _mp_style.ACCENT, (sb_x, thumb_y, 4, thumb_h))
    else:
        # Honest, grounded KRAPNET quiet-frequency empty state
        empty_r = pygame.Rect(SERVER_ROW_X, SERVER_LIST_TOP, SERVER_ROW_W,
                              SERVER_LIST_LIMIT - SERVER_LIST_TOP)
        _mp_style.glass_panel(screen, empty_r, alpha=164, rgb=(10, 14, 18),
                              left_bar=(64, 78, 92), brackets=True,
                              bracket_col=(56, 70, 84), bracket_sz=9)
        cx = empty_r.centerx
        cy = empty_r.centery - 34
        # Subtle animated frequency sweep bar (honours reduced_motion; skips text band)
        if not bool(getattr(STATE, "reduced_motion", False)):
            sweep_u = ((_now_ms() * 0.00035) % 1.0)
            sy = empty_r.y + 8 + int((empty_r.h - 16) * sweep_u)
            if sy < cy - 48 or sy > cy + 106:
                pygame.draw.line(screen, (34, 62, 74), (empty_r.x + 12, sy), (empty_r.right - 12, sy), 1)
        # Minimal signal reticle mark
        pygame.draw.circle(screen, (62, 86, 98), (cx, cy - 26), 14, 1)
        pygame.draw.circle(screen, _mp_style.ACCENT, (cx, cy - 26), 3)
        _mp_style.display_text(screen, cx, cy, "NO ACTIVE SIGNALS ON FREQUENCY", 22,
                               _mp_style.TEXT, align="center")
        m1 = _mp_style.mono_font(11).render(
            "No public relays or local LAN operations are currently broadcasting.",
            True, _mp_style.DIM)
        screen.blit(m1, (cx - m1.get_width() // 2, cy + 34))
        m2 = _mp_style.mono_font(10).render(
            "Start a private match via HOST / JOIN OPERATION, or enter a relay address above.",
            True, _mp_style.MUTED)
        screen.blit(m2, (cx - m2.get_width() // 2, cy + 54))
        m3 = _mp_style.mono_font(10, "semibold").render(
            "LAN AUTO-SCAN: UDP 27018 LISTENING", True, _mp_style.GREEN)
        screen.blit(m3, (cx - m3.get_width() // 2, cy + 84))

    # ── Right Column: Live Relay Comms OR Honest Network Diagnostics ──
    chat_r = pygame.Rect(CHAT_PANEL_X, CHAT_PANEL_Y, CHAT_PANEL_W, CHAT_PANEL_H)
    _mp_style.glass_panel(
        screen, chat_r, alpha=184, rgb=(9, 12, 16),
        left_bar=_mp_style.GREEN if _relay_live else _mp_style.CYAN,
        brackets=True, bracket_col=(56, 68, 78), bracket_sz=7,
    )
    ch_title = "COMMS // GLOBAL RELAY" if _relay_live else "SIGNAL DIAGNOSTICS"
    screen.blit(_mp_style.mono_font(10, "bold").render(ch_title, True, _mp_style.ACCENT),
                (chat_r.x + 12, chat_r.y + 10))
    dot_col = _mp_style.GREEN if _relay_live else _mp_style.CYAN
    pygame.draw.circle(screen, dot_col, (chat_r.right - 16, chat_r.y + 16), 3)
    pygame.draw.line(screen, (44, 52, 62),
                     (chat_r.x + 10, chat_r.y + 28), (chat_r.right - 10, chat_r.y + 28), 1)

    if _relay_live:
        msg_x = chat_r.x + 12
        msg_y = chat_r.y + 36
        msg_w = chat_r.w - 24
        msg_area_h = chat_r.h - 72
        cf_small = _mp_style.mono_font(10)
        rendered_lines = []
        for msg in _chat_messages:
            alpha = min(255, max(90, msg["age"] * 18))
            us = cf_small.render("[%s]" % msg["user"], True, msg["color"])
            us.set_alpha(alpha)
            rendered_lines.append([(us, msg_x)])
            words, line = msg["text"].split(" "), ""
            for w in words:
                test = (line + " " + w).strip() if line else w
                if cf_small.size(test)[0] <= msg_w - 8:
                    line = test
                else:
                    if line:
                        s = cf_small.render(line, True, _mp_style.TEXT)
                        s.set_alpha(alpha)
                        rendered_lines.append([(s, msg_x + 8)])
                    line = w
            if line:
                s = cf_small.render(line, True, _mp_style.TEXT)
                s.set_alpha(alpha)
                rendered_lines.append([(s, msg_x + 8)])
            rendered_lines.append([])
        line_h = 15
        visible_lines = rendered_lines[-(msg_area_h // line_h):]
        for li, entries in enumerate(visible_lines):
            ly = msg_y + li * line_h
            for surf, sx in entries:
                screen.blit(surf, (sx, ly))
        typing_y = chat_r.bottom - 24
        pygame.draw.line(screen, (44, 52, 62),
                         (chat_r.x + 10, typing_y - 5), (chat_r.right - 10, typing_y - 5), 1)
        caret = "|" if (_now_ms() // 500) % 2 else " "
        inp = _fit_text(_chat_input, cf_small, chat_r.w - 28)
        screen.blit(cf_small.render("> " + inp + caret, True, _mp_style.CYAN),
                    (chat_r.x + 12, typing_y))
    else:
        # Honest real-only frequency diagnostics (zero fake chat bots)
        dx = chat_r.x + 14
        dw = chat_r.w - 28
        dy = chat_r.y + 42
        diag_rows = (
            ("LAN SCANNER", "ACTIVE (UDP 27018)", _mp_style.GREEN),
            ("LOCAL ROOMS", "%d DETECTED" % lan_count, _mp_style.GREEN if lan_count else _mp_style.DIM),
            ("MASTER RELAY", "%s:%d" % (_relay_host, _relay_port), _mp_style.TEXT),
            ("RELAY LINK", _rel_st.upper(), _mp_style.ACCENT if _rel_st == "connecting" else _mp_style.MUTED),
        )
        for k_lbl, v_lbl, v_col in diag_rows:
            screen.blit(_mp_style.mono_font(9, "bold").render(k_lbl, True, _mp_style.MUTED), (dx, dy))
            screen.blit(_mp_style.mono_font(11, "semibold").render(
                _fit_text(v_lbl, _mp_style.mono_font(11, "semibold"), dw), True, v_col), (dx, dy + 13))
            dy += 38
        pygame.draw.line(screen, (42, 48, 56), (dx, dy + 2), (dx + dw, dy + 2), 1)
        dy += 14
        notes = (
            "PRIVATE DEPLOYMENT",
            "Use HOST / JOIN OPERATION to",
            "launch a 3D arena match or",
            "paste a squad ROOMCODE@TOKEN.",
            "",
            "Hosted rooms broadcast on LAN",
            "automatically while in lobby.",
        )
        for ni, ln in enumerate(notes):
            col = _mp_style.ACCENT if ni == 0 else _mp_style.DIM
            wt = "bold" if ni == 0 else "regular"
            screen.blit(_mp_style.mono_font(10, wt).render(ln, True, col), (dx, dy + ni * 16))

    # ── Hover Tooltip for Real Server Details ──
    if hovered_server_idx >= 0 and not _refresh_active and not connecting and not kicked_msg:
        name = server_list[hovered_server_idx][0]
        rules = server_rules_for(name)
        if rules:
            tip_w = 340
            tip_lines = ["SOURCE:    %s" % server_region(hovered_server_idx)] + list(rules)
            tip_h = 28 + len(tip_lines) * 15 + 10
            tip_x = min(mouse_pos[0] + 16, WIDTH - tip_w - 10)
            tip_y = min(mouse_pos[1] + 16, HEIGHT - tip_h - 10)
            tip_r = pygame.Rect(tip_x, tip_y, tip_w, tip_h)
            _mp_style.glass_panel(screen, tip_r, alpha=238, rgb=(10, 12, 16),
                                  left_bar=_mp_style.ACCENT, top_bar=_mp_style.ACCENT)
            screen.blit(_mp_style.mono_font(10, "bold").render(_T("mp.server_info"), True, _mp_style.ACCENT),
                        (tip_x + 12, tip_y + 7))
            tf = _mp_style.mono_font(10)
            for li, line in enumerate(tip_lines):
                screen.blit(tf.render(_fit_text(line, tf, tip_w - 22), True, _mp_style.TEXT),
                            (tip_x + 12, tip_y + 25 + li * 15))

    # ── Footer band: Back button + concise key hint ──
    pygame.draw.line(screen, (48, 56, 66),
                     (SERVER_PANEL_X + 26, SERVER_FOOTER_TOP),
                     (SERVER_PANEL_X + SERVER_PANEL_W - 26, SERVER_FOOTER_TOP), 1)
    server_back_btn.x = SERVER_PANEL_X + 26
    server_back_btn.y = SERVER_BACK_Y
    server_back_btn.width = 148
    server_back_btn.rect.x = server_back_btn.x
    server_back_btn.rect.y = server_back_btn.y
    server_back_btn.rect.width = server_back_btn.width
    server_back_btn.rect.height = 34
    server_back_btn.check_hover(mouse_pos)
    _mp_style._glass_cta(
        _UI_PROXY, screen, server_back_btn.rect, _T("mp.back_main_menu"),
        primary=False, accent=_mp_style.ACCENT, key="mp_back", dt=dt,
    )
    hint = _mp_style.mono_font(10).render(
        _T("mp.esc_menu_arena_match_private_roo"), True, _mp_style.DIM)
    screen.blit(hint, (SERVER_PANEL_X + SERVER_PANEL_W - hint.get_width() - 26,
                       SERVER_BACK_Y + 11))

    # Subtle glass glare + scanlines across the monitor screen
    _mp_style.finish_monitor_glass(screen, panel)

    # ── Real disconnect/notice modal (only if caller passes kicked_msg) ──
    if kicked_msg:
        # Full-monitor dark scrim stops server rows / diagnostics bleeding through modal
        scrim = pygame.Surface(panel.size, pygame.SRCALPHA)
        scrim.fill((6, 8, 12, 205))
        screen.blit(scrim, panel.topleft)
        popup_r = pygame.Rect(0, 0, 456, 184)
        popup_r.center = (WIDTH // 2, HEIGHT // 2)
        shadow = pygame.Surface((popup_r.w + 18, popup_r.h + 18), pygame.SRCALPHA)
        shadow.fill((0, 0, 0, 175))
        screen.blit(shadow, (popup_r.x - 6, popup_r.y - 4))
        _mp_style.glass_panel(screen, popup_r, alpha=252, rgb=(18, 13, 14),
                              left_bar=_mp_style.BAD, top_bar=_mp_style.BAD,
                              brackets=True, bracket_col=_mp_style.BAD, bracket_sz=9)
        pygame.draw.rect(screen, (95, 36, 36), popup_r, 1)
        _mp_style.display_text(screen, popup_r.x + 22, popup_r.y + 18,
                               _T("mp.kicked"), 22, _mp_style.BAD)
        pygame.draw.line(screen, (72, 32, 34), (popup_r.x + 22, popup_r.y + 52),
                         (popup_r.right - 22, popup_r.y + 52), 1)
        screen.blit(_mp_style.mono_font(11).render(
            _fit_text(kicked_msg, _mp_style.mono_font(11), popup_r.w - 44), True, _mp_style.TEXT),
            (popup_r.x + 22, popup_r.y + 68))
        kick_dismiss_btn_rect.x = popup_r.centerx - kick_dismiss_btn_rect.w // 2
        kick_dismiss_btn_rect.y = popup_r.bottom - 48
        _mp_style._glass_cta(
            _UI_PROXY, screen, kick_dismiss_btn_rect, _T("mp.dismiss"),
            primary=False, accent=_mp_style.BAD, key="mp_dismiss", dt=dt,
        )
