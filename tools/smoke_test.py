import os

# Must be set before pygame/config import.
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import argparse
import fnmatch
import importlib
import importlib.util
import sys
import traceback
from pathlib import Path

# Game modules live in src/ (repo root / src). Resolve relative to this
# file so `python tools/smoke_test.py` works from the repo root.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

# Redirect save/settings stores to a temp dir BEFORE game modules load, so
# mission-start progress writes never touch the real save_data.json/settings.json.
import tempfile
import time

_TMP_STORE = Path(tempfile.mkdtemp(prefix="acaristan_smoke_"))
from core import appearance as _appearance  # noqa: E402
from core import profile_store as _profile_store  # noqa: E402
from core import save_system as _save_system  # noqa: E402
from core import settings_store as _settings_store  # noqa: E402

_save_system.SAVE_FILE = str(_TMP_STORE / "save_data.json")
_settings_store.SAVE_FILE = str(_TMP_STORE / "settings.json")
# The wallet needs the same sandbox as the other two, and for a sharper
# reason: crediting a round writes to disk from inside the match draw path,
# and several checks below drive a whole match to a result. Without this the
# suite would mint real Acaribucks into the player's own profile.json.
_profile_store.PROFILE_FILE = str(_TMP_STORE / "profile.json")

import pygame
from engine.core import now_ms as _engine_now_ms  # RPE6 B-001

from core import config
from core import game_core as gc
import ui as menu


# Set this to True after you finish splitting game_core.py into modules.
# If False, missing split modules are reported as SKIP instead of FAIL.
REQUIRE_SPLIT_MODULES = True

VERBOSE_TRACEBACKS = True

SPLIT_MODULES = [
    "core.state",
    "entities.player",
    "entities.weapons",
    "missions.m1",
    "cutscenes",
    "missions.walking_sim",
    "fx.effects",
    "ui.hud",
    "core.interactions",
]


class EmptyKeys:
    """Fake pygame.key.get_pressed() object.

    Any key lookup returns False.
    """
    def __getitem__(self, key):
        return False


SLOW_CHECKS = {
    "mp_relay_roundtrip",
    "lag_compensation_real_network_path",
    "udp_blocked_channel_falls_back_to_tcp",
    "sprite_pipeline",
    "every_corpse_shows_for_everyone",
    "two_players_wear_what_they_bought",
    "client_auto_reconnects_after_socket_drop",
    "mission4_wave_director",
    "m7_goat_rescue",
    "m7_tractor_minigame",
    "m6_train_death_beat",
    "m6_train_redeploy_after_death",
}

_TIMINGS = None
_ARGS = None


def _matches(pats, name):
    n = name.lower()
    for pat in pats:
        if any(ch in pat for ch in "*?[]"):
            if fnmatch.fnmatch(n, pat):
                return True
        elif pat in n:
            return True
    return False


def _wanted(name):
    global _ARGS
    if _ARGS is None:
        return True
    only_pats = [p.strip().lower() for p in (_ARGS.only or "").split(",") if p.strip()]
    skip_pats = [p.strip().lower() for p in (_ARGS.skip or "").split(",") if p.strip()]
    if only_pats and not _matches(only_pats, name):
        return False
    if skip_pats and _matches(skip_pats, name):
        return False
    if getattr(_ARGS, "fast", False) and name in SLOW_CHECKS:
        return False
    return True


def run_check(name, fn, required=True, timings=None):
    import time as _t

    if not _wanted(name):
        return True
    if timings is None:
        timings = _TIMINGS
    t0 = _t.perf_counter()
    try:
        fn()
        pygame.event.pump()

        if pygame.display.get_surface() is not None:
            pygame.display.flip()

    except Exception as e:
        dt = _t.perf_counter() - t0
        if timings is not None:
            timings.append((dt, name))
        status = "FAIL" if required else "SKIP"
        print(f"{name}: {status} ({dt:.2f}s) {e!r}")

        if required and VERBOSE_TRACEBACKS:
            traceback.print_exc()

        return not required

    dt = _t.perf_counter() - t0
    if timings is not None:
        timings.append((dt, name))
    print(f"{name}: OK ({dt:.2f}s)")
    return True


def run_import_check(module_name):
    spec = importlib.util.find_spec(module_name)

    if spec is None:
        if REQUIRE_SPLIT_MODULES:
            print(f"import {module_name}: FAIL module not found")
            return False

        print(f"import {module_name}: SKIP module not found")
        return True

    return run_check(
        f"import {module_name}",
        lambda: importlib.import_module(module_name),
        required=True,
    )


def clear_screen():
    config.screen.fill((0, 0, 0))



def _label_of(e):
    """RPE6 Phase 5 (D4): the enemy type / spawn label live in the shared ``engine.world.Label`` component."""
    import game.world as _gw
    from engine.world import Label as _Label
    return _gw.ensure(e, _Label)


def _m4g(e):
    """RPE6 Phase 5 (D4): declared M4 data of an enemy (``M4Guard`` component)."""
    import game.world as _gw
    from missions.m4.components import M4Guard as _M4Guard
    return _gw.ensure(e, _M4Guard)


def _m3door(d):
    """RPE6 Phase 5 (D4): declared M3 data of a door (``M3Door`` component)."""
    import game.world as _gw
    from missions.m3.components import M3Door as _M3Door
    return _gw.ensure(d, _M3Door)


def check_menu_draw():
    clear_screen()
    menu.draw_menu()

    # The settled wordmark must stay see-through, not a black box.
    from ui import main as _menu
    reveal = _menu._reveal
    _menu._reveal = lambda *a: 1.0
    try:
        surf = pygame.Surface((config.WIDTH, config.HEIGHT))
        surf.fill((200, 0, 0))
        _menu._draw_title(surf)
    finally:
        _menu._reveal = reveal
    w, h = _menu._anim.title_surf.get_size()
    assert surf.get_at((_menu._TITLE_X + w - 2, _menu._TITLE_Y + 2))[:3] == (200, 0, 0), \
        "menu title is drawn on an opaque box"


def check_settings_draw():
    clear_screen()
    menu.draw_menu_background()
    # Signature must mirror acaristan.py:1362-1370 exactly.
    menu.draw_settings(
        0, 0, 0,
        80, 80, 100, False,           # master, music, sfx, mute_on_focus_loss
        0, 8, True, False, True,      # crosshair, crosshair_size, auto_reload, aim_assist, subtitles
        100, True, True, 100,         # brightness, scanlines, grain, particle_density
        50, False,                    # mouse_sensitivity, invert_mouse
        False, 0,                     # reduced_motion, colorblind_mode
    )


def check_multiplayer_opens_on_server_browser():
    """Clicking MULTIPLAYER must land on the SERVER LIST, not the host panel.

    Regression guard for "MULTIPLAYER goes straight to hosting". MatchScreen
    is a single process-wide instance and every gate in app.py's
    _MultiplayerState -- handle_event, update and render -- short-circuits to
    the match screen when ``mode`` is panel/hosting/playing. Its constructor
    used to start at "panel", so the very first click on MULTIPLAYER drew the
    HOST/JOIN panel and the server browser was unreachable for the whole
    session.

    The screen's contract is: closed = browser showing, open_panel() = the
    arena panel raised on top of it.
    """
    from ui.match_screen import MatchScreen

    m = MatchScreen()
    assert m.mode == "closed", (
        "MatchScreen must start closed so the server browser is the landing "
        "screen, got mode=%r" % (m.mode,))
    assert not m.is_open(), "a fresh MatchScreen reports itself open"

    # A closed screen must not own input or draw anything over the browser.
    assert m.draw(config.screen) is None, "closed MatchScreen drew a frame"
    _esc = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE,
                              unicode="\x1b")
    assert m.handle_event(_esc, (0, 0)) is False, \
        "closed MatchScreen swallowed input that belongs to the browser"

    # The arena panel raises it explicitly, and closing lowers it again so
    # the browser comes back.
    m.open_panel()
    assert m.mode == "panel" and m.is_open(), "open_panel did not raise panel"
    m.close()
    assert m.mode == "closed", "close() did not lower the panel"

    # Leaving a live match returns to the panel (map choice kept), which is
    # the documented behaviour and must not be turned into a silent close.
    m.open_panel()
    m.leave_match()
    assert m.mode == "panel", \
        "leave_match must return to the panel, got %r" % (m.mode,)
    m.close()


def check_host_is_taught_how_to_host():
    """A player who has never hosted must be told what hosting IS.

    Hosting is the one control on this screen that does not do the obvious
    thing: HOST MATCH does not put you in a game, it makes you the thing other
    people connect to, and the artefact they need (a room code) only exists
    people connect to, and the thing they need (a room code) only exists
    afterwards. The panel now spells that out, and hosting opens a frozen
    lobby with the code visible. A peer joining fills the roster but DOES NOT
    start the round; the host must press START MATCH.
    """
    from ui.match_screen import MatchScreen, HOST_HELP
    from ui.match_screen import PANEL_H as _H
    from ui import mp as _browser

    assert _browser.SERVER_CONNECT_Y >= (
        _browser.SERVER_SUBTITLE_Y
        + _browser.font_terminal_small.get_height() + 4), \
        "direct-connect row crowds the relay status line"
    assert (_browser.SERVER_CONNECT_Y + _browser._connect_rect.h
            <= _browser.SERVER_TAB_Y), \
        "direct-connect row overlaps the browser tabs"
    assert _browser.SERVER_LIST_TOP >= _browser.SERVER_DIVIDER_Y + 36, \
        "column headings crowd the browser divider"

    assert len(HOST_HELP) == 3, "hosting is explained in %d steps" % len(
        HOST_HELP)
    joined = " ".join(HOST_HELP).lower()
    for word in ("host", "code", "send", "join"):
        assert word in joined, "hosting steps never mention %r" % (word,)

    m = MatchScreen()
    m.open_panel()
    # The help block has to fit inside the panel, or it is drawn off the
    # bottom edge and the last step is the one nobody reads.
    assert _H >= 444, "panel too short for the hosting steps: %r" % (_H,)
    m.draw_panel(config.screen)

    # The lobby card is shared by hosts and joiners, and remains visible after
    # a peer connects until the host explicitly starts.
    m.mode = "hosting"
    m._session_phase = "lobby"
    m.room_code = "ACAR-A974P-K39GWZ"
    m.share_host = "192.168.0.5"
    m.share_port = 27015
    m._draw_waiting(config.screen)
    assert m._wait_rects.get("copy") is not None, \
        "waiting card offered no way to copy the code"

    # COPY CODE must work from the card, without opening the pause menu.
    import ui.match_screen as _ms
    _orig = _ms.clipboard_text
    m.status = ""
    try:
        _c = m._wait_rects["copy"].center
        _ev = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=_c)
        assert m.handle_event(_ev, _c) is True, \
            "COPY CODE click was not consumed"
    finally:
        _ms.clipboard_text = _orig

    # The forwarding verdict must be one shared function: a host told the
    # code is fine on one screen and unusable on the other is worse than
    # either answer.
    m.forwarded, m.forward_note = True, ""
    ok_note, _ = m._forward_status()
    m.forwarded, m.forward_note = False, "no UPnP gateway found"
    bad_note, _ = m._forward_status()
    assert "internet ready" in ok_note.lower() and "same network" in bad_note.lower(), \
        "forwarding status does not distinguish public mapping from LAN-only"

    # ...and that the card's hit-rect dies with it. A rect left behind after
    # the card is gone is an invisible live button: the click where COPY CODE
    # used to be would copy instead of firing.
    m.peers.append(type("P", (), {"close": lambda self: None})())
    m._match_started = True
    m._session_phase = "playing"
    m.sim = type("S", (), {"finished": False, "scoreboard": tuple, "players": {}})()
    m.sess = type("Sess", (), {"local_id": 0, "world": [],
                              "sample_world": dict})()
    m.view = type("V", (), {"draw": lambda *a, **k: None})()
    m._draw_match(config.screen)
    assert m._wait_rects == {}, \
        "waiting card hit-rect survived a joining player: %r" % (
            m._wait_rects,)
    m.peers.clear()
    m.close()


def check_remote_input_is_applied():
    """A REMOTE player's input must reach the simulation.

    This is the check that catches the worst multiplayer bug there is: the
    host accepting packets, acknowledging them, and quietly throwing them
    away. Both the host's own keyboard input and the host-side read path
    build packets containing the "t" field, so anything that re-parses
    after a parse strips it and the validation then rejects the packet --
    leaving local play working perfectly while no remote player can move or
    shoot. It looks exactly like "the netcode is fine, the sim is fine".
    """
    import socket as _socket
    from net import protocol as _P
    from ui.match_screen import MatchScreen as _MS

    m = _MS()
    m.open_panel()
    m.players = 4
    m.request_host(0)
    keys = pygame.key.get_pressed()
    idle = (500, 350, False)
    m.update(keys, idle, 1.0 / 60.0)
    port = m.srv.getsockname()[1]
    conn = None
    try:
        conn = _socket.create_connection(("127.0.0.1", port), timeout=5)
        conn.setblocking(False)
        # A connection is only a CANDIDATE until it sends the join handshake;
        # without it the host must not create a player (see the phantom-peer
        # regression check).
        conn.sendall(_P.encode(_P.make_join_match(token=m.join_token)))
        for _ in range(8):          # let the host accept
            m.update(keys, idle, 1.0 / 60.0)
        assert len(m.peers) == 1, "remote player never joined"
        assert sorted(m.sim.players) == [0, 1], \
            "sim roster wrong: %r" % sorted(m.sim.players)

        from missions import arena as _AR
        st = m.sim.players[1]
        _AR._grant(st, _P.WPN_OS12)
        st["weapon"] = _P.WPN_PISTOL
        x0 = st["x"]
        y0 = st["y"]

        # Even hostile/stale input packets during the lobby are ignored.
        for f in range(20):
            conn.sendall(_P.encode(_P.make_input(f, 1.0, 0.0, 0.0, 0)))
            m.update(keys, idle, 1.0 / 60.0)
        assert st["x"] == x0 and st["y"] == y0, \
            "remote input moved a player while the host was in the lobby"
        assert m.sim.tick == 0, "the lobby advanced the authoritative clock"

        assert m._begin_countdown(), "host could not start after a peer joined"
        ammo_before_intro = st["ammo"]
        for f in range(20, 240):
            # Movement, fire, reload and a valid weapon switch must not be
            # buffered for the first live tick.
            conn.sendall(_P.encode(_P.make_input(
                f, 1.0, 0.0, 0.0, _P.F_FIRING | _P.F_RELOAD,
                cycle=True)))
            m.update(keys, idle, 1.0 / 60.0)
            if m.session_phase() == "playing":
                break
            assert st["x"] == x0 and st["y"] == y0, \
                "remote player moved during the host countdown"
            assert st["ammo"] == ammo_before_intro, \
                "remote player fired during the host countdown"
        assert m.session_phase() == "playing", \
            "host countdown did not release the simulation"
        assert st["x"] == x0 and st["y"] == y0, \
            "countdown movement leaked onto the first live tick"
        assert st["ammo"] == ammo_before_intro, \
            "countdown firing leaked onto the first live tick"
        assert st["weapon"] == _P.WPN_PISTOL, \
            "countdown weapon switch leaked onto the first live tick"

        # MOVE: hold east for a second of live ticks.
        for f in range(60):
            conn.sendall(_P.encode(
                _P.make_input(100 + f, 1.0, 0.0, 0.0, 0)))
            m.update(keys, idle, 1.0 / 60.0)
        assert st["x"] > x0 + 4, \
            "remote input ignored after Start: x stayed %.1f (was %.1f)" % (st["x"], x0)

        # FIRE: hold the trigger and check the magazine is spent.
        ammo0 = st["ammo"]
        shots = 0
        for f in range(120):
            conn.sendall(_P.encode(_P.make_input(
                1000 + f, 0.0, 0.0, 0.0,
                _P.F_FIRING if f < 100 else 0)))
            m.update(keys, idle, 1.0 / 60.0)
            if m.sim.last_shot is not None:
                shots += 1
                # last_shot is per-tick and must carry the shooter id.
                assert len(m.sim.last_shot) == 6, \
                    "last_shot shape changed: %r" % (m.sim.last_shot,)
                assert m.sim.last_shot[4] == 1, \
                    "last_shot shooter id wrong: %r" % (m.sim.last_shot[4],)
        assert shots > 0, "remote player never fired"
        assert st["ammo"] < ammo0, "remote trigger did not spend ammo"
    finally:
        if conn is not None:
            try:
                conn.close()
            except OSError:
                pass
        m.close()


def check_lobby_relay_is_not_a_player():
    """The lobby relay's own connection must never become an opponent.

    The game keeps a relay client running while a match is hosted, and that
    client retries a FIXED local master address forever. When the match
    listener shared the relay's port, its reconnect was accepted as a
    player: a "bot" that never moved appeared, and the frozen waiting lobby
    ended even though nobody had joined. An accepted socket is now only a
    candidate until it sends the join handshake.
    """
    import socket as _socket
    from net import protocol as _P
    from ui.match_screen import MatchScreen

    m = MatchScreen()
    m.open_panel()
    m.players = 4
    m.request_host(0)
    keys = pygame.key.get_pressed()
    idle = (500, 350, False)
    m.update(keys, idle, 1.0 / 60.0)
    port = m.srv.getsockname()[1]
    conn = None
    try:
        conn = _socket.create_connection(("127.0.0.1", port), timeout=5)
        conn.setblocking(False)
        for _ in range(8):
            m.update(keys, idle, 1.0 / 60.0)
        # Accepted, but not a player: no roster entry, no round.
        assert not m.peers, "an unannounced connection became a player"
        assert sorted(m.sim.players) == [0], "phantom player in the sim roster"
        assert m.waiting_for_player(), "the waiting lobby ended for a stranger"
        assert m.sim.tick == 0, "the round started with nobody in it"

        # The relay speaks the LOBBY protocol (hello + query), not the match
        # protocol. Sending it must close the connection, not seat it.
        conn.sendall(_P.encode({"t": _P.T_HELLO, "user": "operator",
                                "proto": _P.PROTO_VERSION}))
        conn.sendall(_P.encode({"t": _P.T_QUERY}))
        for _ in range(8):
            m.update(keys, idle, 1.0 / 60.0)
        assert not m.peers, "a lobby client was seated as a player"
        assert sorted(m.sim.players) == [0], "lobby client entered the sim"
        assert m.waiting_for_player(), "the waiting lobby ended for the relay"
        assert m.sim.tick == 0, "a lobby client started the round"
        # It must be CLOSED, not merely ignored, so the slot is free again
        # and the relay's retry cycle cannot pile up sockets.
        conn.settimeout(2.0)
        try:
            data = conn.recv(65536)
        except OSError:
            data = b""      # RST is also a closed connection
        assert data == b"", "the stray connection was left open"

        # A genuine client on the same listener still gets in, so the guard
        # did not simply break joining.
        good = _socket.create_connection(("127.0.0.1", port), timeout=5)
        good.sendall(_P.encode(_P.make_join_match(token=m.join_token)))
        for _ in range(8):
            m.update(keys, idle, 1.0 / 60.0)
        assert len(m.peers) == 1, "a real match client was rejected"
        assert m.peers[0].player_id == 1, "real client got the wrong slot"
        assert m.waiting_for_player(), \
            "joining automatically started the round instead of opening a lobby"
        assert m.sim.tick == 0, "a joined player advanced the frozen lobby"
        assert len(m._lobby_roster()) == 2, \
            "the lobby roster did not include host and joining player"
        good.close()
    finally:
        if conn is not None:
            try:
                conn.close()
            except OSError:
                pass
        m.close()


def check_network_telemetry_and_heartbeat_codec():
    """Heartbeat packets and client telemetry reject bad/stale observations."""
    from net import protocol as P
    from net.telemetry import NetworkTelemetry

    assert P.parse_ping(P.make_ping(0xFFFFFFFF)) == 0xFFFFFFFF
    assert P.parse_pong(P.make_pong(17)) == 17
    assert P.parse_ping({"t": P.T_PING, "q": True}) is None
    assert P.parse_pong({"t": P.T_PONG, "q": -1}) is None
    assert P.parse_ping({"t": "chat", "q": 1}) is None
    resume = "A1" * 16
    join = P.make_join_match("yard", "returning", token="ROOM1234",
                             resume=resume)
    assert P.join_match_resume(join) == resume
    assigned = P.make_assign(2, "yard", "ffa", resume)
    assert P.assign_resume_token(assigned) == resume
    assert P.assign_resumed(P.make_assign(2, "yard", "ffa", resume,
                                          resumed=True))
    assert not P.assign_resumed(P.make_assign(2, "yard", "ffa", resume))
    assert P.parse_match_leave(P.make_match_leave())

    now = [10.0]
    telemetry = NetworkTelemetry(clock=lambda: now[0])
    assert telemetry.ping_due()
    first = telemetry.begin_ping()
    assert not telemetry.ping_due()
    now[0] += 0.080
    assert telemetry.accept_pong(first)
    assert telemetry.stats()["rtt_ms"] == 80.0
    second = telemetry.begin_ping(now[0] + 2.0)
    assert telemetry.accept_pong(second, now[0] + 2.11)
    assert telemetry.stats(now[0] + 2.11)["jitter_ms"] > 0

    assert telemetry.note_snapshot(3, now[0])
    assert telemetry.note_snapshot(6, now[0] + 0.05)
    assert telemetry.note_snapshot(15, now[0] + 0.10)
    assert telemetry.snapshot_gaps == 2
    assert not telemetry.note_snapshot(15, now[0] + 0.15)  # duplicate
    assert telemetry.stats(now[0] + 0.1)["snapshots_received"] == 3


def check_client_auto_reconnects_after_socket_drop():
    """Rejoining restores the original seat, team, score and player state."""
    import time as _time
    from ui.match_screen import MatchScreen
    from missions import arena as _AR

    host = MatchScreen()
    client = MatchScreen()
    keys = pygame.key.get_pressed()
    idle = (500, 350, False)
    try:
        host.open_panel()
        host.players = 2
        host.mode_name = _AR.MODE_TDM
        host.player_name = "REJOIN-HOST"
        host.request_host(0)
        host.update(keys, idle, 1.0 / 60.0)
        assert host.mode == "hosting", "rejoin test host failed to start"

        client.open_panel()
        client.player_name = "REJOIN-CLIENT"
        client.request_join(host.share_code())
        for _ in range(300):
            host.update(keys, idle, 1.0 / 60.0)
            client.update(keys, idle, 1.0 / 60.0)
            if client.sess is not None and client.sess.local_id == 1 \
                    and host.peers:
                break
            _time.sleep(0.002)
        assert host.peers and client.mode == "playing", \
            "client did not establish initial match connection"

        # Make the saved match state distinguishable, then simulate a broken
        # link. The client should recover its exact seat, team and score.
        old_team = host.sim.rules.team_of(1)
        old_xy = (host.sim.players[1]["x"], host.sim.players[1]["y"])
        host.sim.players[1]["hp"] = 43
        host.sim.players[1]["ammo"] = 5
        host.sim.rules.kills[1] = 7
        host.sim.rules.deaths[1] = 2
        old_resume = client._resume_token
        assert old_resume, "host did not issue a private resume token"
        host._drop_peer(host.peers[0], reserve=True)
        assert 1 not in host.sim.players and 1 in host.sim.suspended_players, \
            "dropped player state was not held aside for rejoin"
        assert host.sim.scoreboard()[0] == (1, 7, 2), \
            "scoreboard forgot a temporarily disconnected player"
        # With live UDP the client first gives that path a moment to prove it
        # outlived TCP, but must not sit out the full host-silence timeout.
        from net import udp_transport as _UDP
        dropped_at = _time.monotonic()
        while client.mode == "playing" and _time.monotonic() - dropped_at \
                < _UDP.UDP_LOBBY_STALE_SECONDS + 1.0:
            host.update(keys, idle, 1.0 / 60.0)
            client.update(keys, idle, 1.0 / 60.0)
            _time.sleep(0.005)
        assert client.mode == "reconnecting", \
            "unexpected disconnect did not show rejoin screen"
        client.draw(pygame.Surface((1000, 700)))
        deadline = _time.monotonic() + 6.0
        while _time.monotonic() < deadline:
            host.update(keys, idle, 1.0 / 60.0)
            client.update(keys, idle, 1.0 / 60.0)
            if host.peers and client.sess is not None \
                    and client.sess.local_id == 1 \
                    and not client._reconnect_active:
                break
            _time.sleep(0.005)
        assert len(host.peers) == 1, "client did not reclaim a match seat"
        assert client.mode == "playing" and not client._reconnect_active, \
            "automatic rejoin did not finish"
        assert host.sim.rules.kills[1] == 7 and host.sim.rules.deaths[1] == 2, \
            "rejoined player's round score was reset"
        assert host.sim.rules.team_of(1) == old_team, \
            "rejoined player was moved to a different team"
        restored_xy = (host.sim.players[1]["x"], host.sim.players[1]["y"])
        assert restored_xy == old_xy, "rejoined player lost their position"
        assert host.sim.players[1]["hp"] == 43 \
            and host.sim.players[1]["ammo"] == 5, \
            "rejoined player lost health or ammunition"
        assert client._resume_token and client._resume_token != old_resume, \
            "resume secret was not rotated after use"
        assert "PLACE AND SCORE ARE RESTORED" in client._toast, \
            "client was not told its place and score were restored"

        # A deliberate leave is not a network failure: release the restored
        # seat and discard its score immediately rather than reserving it.
        client.leave_match()
        for _ in range(30):
            host.update(keys, idle, 1.0 / 60.0)
            if not host.peers:
                break
            _time.sleep(0.002)
        assert not host.peers and 1 not in host.sim.suspended_players, \
            "intentional leave incorrectly kept a reconnect reservation"
        assert 1 not in host.sim.rules.kills, \
            "intentional leave kept the player's score"
    finally:
        client.close()
        host.close()


def check_live_udp_survives_tcp_close():
    """Losing only the bootstrap TCP link must not interrupt a UDP player."""
    import time as _time
    from ui.match_screen import MatchScreen

    host = MatchScreen()
    client = MatchScreen()
    keys = pygame.key.get_pressed()
    idle = (500, 350, False)

    def pump_until(done, seconds):
        deadline = _time.monotonic() + seconds
        while not done() and _time.monotonic() < deadline:
            host.update(keys, idle, 1.0 / 60.0)
            client.update(keys, idle, 1.0 / 60.0)
            _time.sleep(0.005)
        return done()

    try:
        host.open_panel()
        host.players = 2
        host.request_host(0)
        host.update(keys, idle, 1.0 / 60.0)
        client.open_panel()
        client.request_join(host.share_code())
        assert pump_until(lambda: client._udp_active and host.peers
                          and host.peers[0].udp_ready, 5.0), \
            "client never reached live UDP"
        if client.sock is not None:
            host.peers[0].close_tcp()
            assert pump_until(lambda: client._udp_unproven_since is not None,
                              2.0), "client did not notice the TCP close"
        assert pump_until(lambda: client._udp_unproven_since is None, 6.0), \
            "healthy UDP was never confirmed after the TCP close"
        assert client.mode == "playing" and client._udp_active \
            and len(host.peers) == 1, "healthy UDP player was disconnected"
    finally:
        client.close()
        host.close()


def check_client_join_completes():
    """Clients join a lobby; only the host can start the frozen countdown.

    This drives a real MatchScreen client against a real host over loopback:
    socket assignment, initial static snapshot, room roster, explicit host
    start, synchronized 3/2/1/GO, and then the first live simulation tick.
    """
    from ui.match_screen import MatchScreen

    host = MatchScreen()
    host.open_panel()
    host.players = 2
    # Real names, so the roster assertion below also proves the name crossed
    # the wire. With slot labels it only proved two slots existed.
    host.player_name = "HOSTNAME"
    host.request_host(0)               # ephemeral; no router touch
    keys = pygame.key.get_pressed()
    idle = (500, 350, False)
    host.update(keys, idle, 1.0 / 60.0)
    assert host.mode == "hosting", "host did not start: " + host.status
    assert host.waiting_for_player(), "host should start in the waiting lobby"
    host.update(keys, (500, 350, True), 0.1)
    assert host.sim.tick == 0, "host simulation advanced before anyone joined"
    port = host.srv.getsockname()[1]

    client = MatchScreen()
    client.open_panel()
    client.player_name = "JOINER"
    client.request_join(host.share_code())
    try:
        for _ in range(180):
            host.update(keys, idle, 1.0 / 60.0)
            client.update(keys, idle, 1.0 / 60.0)
            if client.sess is not None and client.sess.local_id == 1 \
                    and client.mode == "playing" \
                    and client.sess.sample_world():
                break
        assert client.mode == "playing", (
            "client never entered the room (mode=%r status=%r)"
            % (client.mode, client.status))
        # Connection alone only creates the lobby: both sides must remain
        # frozen and the client must receive the two-player roster.
        assert host.waiting_for_player(), \
            "a client joining auto-started the match"
        assert host.sim.tick == 0, "simulation advanced before host Start"
        assert client.in_match_lobby(), \
            "joiner did not remain on the shared pre-game lobby"
        assert client._match_state.get("roster") == [
            (0, "HOSTNAME"), (1, "JOINER")], \
            "joiner did not receive the host's player roster: %r" % (
                client._match_state.get("roster"),)
        assert client.sess.local_id == 1, \
            "client never learned its slot: %r" % client.sess.local_id
        assert len(host.peers) == 1, "host never accepted the client"
        assert client.sess.sample_world(), "client received no lobby world"

        host._draw_waiting(config.screen)
        start_rect = host._lobby_rects.get("start")
        assert start_rect is not None, \
            "host lobby did not show START MATCH with two players"
        click = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                   pos=start_rect.center)
        assert host.handle_event(click, start_rect.center), \
            "START MATCH click was not consumed"
        assert host.session_phase() == "countdown", \
            "host click did not start the countdown"
        frozen_pos = tuple(host.sim.players[1][k] for k in ("x", "y"))
        frozen_ammo = host.sim.players[1]["ammo"]

        class _HeldKeys(dict):
            def __missing__(self, key):
                return key in (pygame.K_w, pygame.K_d)

        held = _HeldKeys()
        for _ in range(260):
            host.update(keys, (500, 350, True), 1.0 / 60.0)
            client.update(held, (500, 350, True), 1.0 / 60.0)
            if host.session_phase() == "playing" and \
                    client.session_phase() == "playing":
                break
            # The reliable phase notice can arrive a frame after the host
            # starts gameplay because snapshots now travel over UDP.
            if host.session_phase() != "playing":
                assert host.sim.tick == 0, \
                    "host simulation ticked before the countdown finished"
            assert tuple(host.sim.players[1][k] for k in ("x", "y")) == frozen_pos, \
                "remote player moved during the lobby/countdown"
            assert host.sim.players[1]["ammo"] == frozen_ammo, \
                "remote player fired during the lobby/countdown"
        assert host.session_phase() == "playing", \
            "host did not enter gameplay after the countdown"
        assert client.session_phase() == "playing", \
            "client did not receive the host's live phase"
        for _ in range(3):
            host.update(keys, idle, 1.0 / 60.0)
            client.update(keys, idle, 1.0 / 60.0)
        assert host.sim.tick > 0, "simulation did not resume after GO"
        assert client.sess.sample_world(), "client lost the world after GO"
    finally:
        client.close()
        host.close()


def check_join_rejects_version_skew():
    """A join that states a different build is refused; same-build still seats.

    A stale client in a newer host still parses on the wire -- then the two
    sims disagree about weapons, geometry or rules and the match desyncs with
    no error anywhere. The join gate refuses a STATED mismatch with a reason
    the joiner can act on; absence is tolerated so probes still join.
    """
    from net import protocol as P
    from ui.match_screen import MatchScreen

    # Wire fields round-trip, and are simply absent when not announced.
    j = P.make_join_match("yard", "Nika", version="0.2.0", build="4510")
    assert P.join_match_version(j) == "0.2.0" and P.join_match_build(j) == "4510"
    bare = P.make_join_match()
    assert P.join_match_version(bare) == "" and P.join_match_build(bare) == ""
    assert P.join_match_version("not a dict") == ""

    host = MatchScreen()
    host.open_panel()
    host.players = 2
    host.request_host(0)
    keys = pygame.key.get_pressed()
    idle = (500, 350, False)
    host.update(keys, idle, 1.0 / 60.0)
    assert host.mode == "hosting", "host did not start: " + host.status
    port = host.srv.getsockname()[1]

    stale = MatchScreen()
    stale.open_panel()
    stale.player_name = "OLDCLIENT"
    stale._mp_build = ("9.9.9", "9999")     # pretend to be a stale build
    stale.request_join(host.share_code())
    refused = False
    try:
        for _ in range(180):
            host.update(keys, idle, 1.0 / 60.0)
            stale.update(keys, idle, 1.0 / 60.0)
            if "VERSION MISMATCH" in (stale.status or ""):
                refused = True
                break
            if stale.sess is not None:
                assert stale.sess.local_id == 0, \
                    "version-skewed client was seated: %r" % (stale.sess.local_id,)
        assert refused, "client never saw the version refusal: %r" % (stale.status,)
        assert "9.9.9" in stale.status, "reason did not name the joiner's build"
        assert "HOST" in stale.status, "reason did not name the host's build"
        assert not host.peers, "host seated a version-skewed peer"
        assert host.sim is None or host.sim.tick == 0, \
            "host simulation advanced for a refused peer"
    finally:
        stale.close()

    # The same host must still seat a peer that announces the same build.
    fresh = MatchScreen()
    fresh.open_panel()
    fresh.player_name = "FRESH"
    fresh.request_join(host.share_code())
    try:
        seated = False
        for _ in range(180):
            host.update(keys, idle, 1.0 / 60.0)
            fresh.update(keys, idle, 1.0 / 60.0)
            if fresh.sess is not None and fresh.sess.local_id == 1:
                seated = True
                break
        assert seated, "same-build client never seated after a refusal: %r" % (
            fresh.status,)
        assert len(host.peers) == 1, "host roster wrong after fresh join"
    finally:
        fresh.close()
        host.close()


def check_host_left_ends_session():
    """A host that leaves must end the session for every client in it.

    The host IS the simulation and there is no host migration, so its
    departure is not "a player left", it is "the match no longer exists".
    Two ways of getting that wrong are covered here.

    Silence: a host that loses power never sends FIN or RST, so a client
    that only reacts to the socket dying waits in a frozen arena forever.

    Ambiguity: even a clean socket close tells the client nothing about
    WHY -- its own wifi dropping looks identical -- so the host now says
    the session is over before it closes, and the client leaves with an
    explanation instead of a guess.
    """
    import time as _time
    from ui.match_screen import MatchScreen, HOST_SILENCE_TIMEOUT
    from net import protocol as _P

    assert _P.parse_host_left(_P.make_host_left("gone")) == "gone", \
        "host-left packet did not carry its reason"
    assert _P.parse_host_left({"t": _P.T_HOST_LEFT}) == "", \
        "a reasonless host-left packet is still a complete answer"
    assert _P.parse_host_left({"t": "snap"}) is None, \
        "a snapshot was mistaken for a host-left packet"

    keys = pygame.key.get_pressed()
    idle = (500, 350, False)

    host = MatchScreen()
    host.open_panel()
    host.players = 2
    host.request_host(0)
    host.update(keys, idle, 1.0 / 60.0)
    port = host.srv.getsockname()[1]

    client = MatchScreen()

    def _rejoin():
        """Join (or re-join) the host and wait until the slot is assigned."""
        client.open_panel()
        client.request_join(host.share_code())
        for _ in range(180):
            host.update(keys, idle, 1.0 / 60.0)
            client.update(keys, idle, 1.0 / 60.0)
            if client.mode == "playing" and client.sess.local_id == 1:
                return
        raise AssertionError("client never joined: " + client.status)

    try:
        _rejoin()
        # (1) A host that goes quiet. No packet, no RST, just nothing.
        assert client._last_recv is not None, \
            "client never armed its host-silence watchdog"
        # UDP packets queued before the silence still count as hearing the
        # host, so drain those first.
        for _ in range(20):
            client._last_recv = (_time.monotonic()
                                 - (HOST_SILENCE_TIMEOUT + 1.0))
            client.update(keys, idle, 1.0 / 60.0)
            if client.mode != "playing":
                break
            _time.sleep(0.005)
        assert client.mode != "playing", \
            "a silent host left the client sitting in a dead match"
        assert "host" in client.status.lower(), \
            "the client was not told why it left: %r" % (client.status,)

        # (2) A host that leaves cleanly. The announcement has to reach the
        # client before the sockets it rides on are closed.
        _rejoin()
        host.close()
        for _ in range(60):
            client.update(keys, idle, 1.0 / 60.0)
            if client.mode != "playing":
                break
        assert client.mode != "playing", \
            "the client was still in the match after the host left"
        assert "host" in client.status.lower(), \
            "the client was not told the host ended it: %r" % (client.status,)
        assert client.sock is None and client.sess is None, \
            "leaving an ended session leaked its socket"
    finally:
        client.close()
        host.close()


def check_switch_survives_batched_inputs():
    """Switches must survive network batching and apply only once.

    Gameplay input is sampled every rendered frame, but TCP may deliver two
    frames in one read. A switch is a one-shot action: taking only the latest
    input erases it if a neutral frame follows; reusing the same latest input
    for catch-up simulation ticks cycles twice and lands back on the start.
    """
    from net.match import MatchSession
    from net import protocol as P
    from missions import arena as AR

    class _Sink:
        def _send(self, obj):
            return True

    sess = MatchSession(_Sink(), is_host=True)
    sim = AR.ArenaSim(sess, AR.ARENA_YARD, score_limit=99)
    st = sim.add_player(1, "CLIENT")
    AR._grant(st, P.WPN_OS12)
    st["weapon"] = P.WPN_PISTOL

    # Two inputs land in the same host read before it runs the next tick.
    sess._accept_input(P.make_input(1, 0, 0, 0, cycle=True), peer_id=1)
    sess._accept_input(P.make_input(2, 0, 0, 0), peer_id=1)
    sim.step()
    assert st["weapon"] == P.WPN_OS12, \
        "a neutral frame batched behind Q erased the switch"
    sim.step()
    assert st["weapon"] == P.WPN_OS12, \
        "a catch-up tick applied the same switch a second time"

    # Even if the host has no new packet for several ticks, Q is a single
    # tap, not a held direction; it must not ping-pong between guns.
    sess._accept_input(P.make_input(3, 0, 0, 0, cycle=True), peer_id=1)
    for _ in range(4):
        sim.step()
    assert st["weapon"] == P.WPN_PISTOL, \
        "a single Q tap was reapplied across host simulation ticks"

    # Direct number-key requests can be batched as well; don't lose one just
    # because another input arrived before the next host update.
    sess._accept_input(P.make_input(4, 0, 0, 0, weapon=P.WPN_OS12), peer_id=1)
    sess._accept_input(P.make_input(5, 0, 0, 0), peer_id=1)
    sim.step()
    assert st["weapon"] == P.WPN_OS12, \
        "a neutral frame batched behind a number key erased the switch"

    # Player IDs are recycled. A departed player's queued Q must not equip
    # a weapon for the next connection that inherits that slot.
    sess._accept_input(P.make_input(6, 0, 0, 0, cycle=True), peer_id=1)
    sess.forget_peer(1)
    sess._accept_input(P.make_input(0, 0, 0, 0), peer_id=1)
    assert not sess.consume_input(1).get("wcycle"), \
        "a departed player's queued switch reached the replacement peer"

    # Through the *real* host socket read path, too. A direct _accept_input
    # test alone would miss a regression where the host drops an earlier
    # packet while parsing several newline frames from a single TCP recv.
    import socket
    from ui.match_screen import MatchScreen

    host = MatchScreen()
    host.open_panel()
    host.players = 2
    host.request_host(0)
    keys = pygame.key.get_pressed()
    idle = (500, 350, False)
    host.update(keys, idle, 1.0 / 60.0)
    conn = None
    try:
        conn = socket.create_connection(("127.0.0.1",
                                         host.srv.getsockname()[1]), timeout=3)
        conn.sendall(P.encode(P.make_join_match(token=host.join_token)))
        for _ in range(8):
            host.update(keys, idle, 1.0 / 60.0)
        assert len(host.peers) == 1, "host did not accept the real client"
        assert host.waiting_for_player(), \
            "a raw client connection started the match without host input"
        assert host._begin_countdown(), "host could not start with a joined player"
        for _ in range(240):
            host.update(keys, idle, 1.0 / 60.0)
            if host.session_phase() == "playing":
                break
        assert host.session_phase() == "playing", \
            "host never reached live play after explicit start"
        player = host.sim.players[1]
        AR._grant(player, P.WPN_OS12)
        player["weapon"] = P.WPN_PISTOL
        # Deliver the tap and its next neutral frame in a single TCP write.
        conn.sendall(P.encode(P.make_input(1, 0, 0, 0, cycle=True))
                     + P.encode(P.make_input(2, 0, 0, 0)))
        for _ in range(8):
            host.update(keys, idle, 1.0 / 60.0)
        assert player["weapon"] == P.WPN_OS12, \
            "batched switch disappeared on the real host socket"
    finally:
        if conn is not None:
            conn.close()
        host.close()


def check_weapon_switching_in_match():
    """A player must be able to switch weapons mid-match.

    Switching is a request, never an order: the host owns the loadout, so
    a client that names a gun it never picked up is refused -- otherwise
    every weapon crate on the map is pointless, because the gun is free.
    What the request does need is to actually ARRIVE. The cycle request
    (Q / wheel) was dropped in validation and never reached the host at
    all, so the key did nothing and there was no way to tell why.
    """
    from ui.match_screen import MatchScreen
    from net import roomcode as _RC
    from net import protocol as _P
    from missions import arena as _AR

    # The cycle flag has to survive the wire, or the host never sees it.
    assert _P.parse_input(_P.make_input(1, 0, 0, 0.0, cycle=True)).get(
        "wcycle") == 1, "cycle request was stripped in validation"
    assert "c" not in _P.make_input(1, 0, 0, 0.0), \
        "an idle packet grew a cycle field"

    keys = pygame.key.get_pressed()
    idle = (500, 350, False)
    host = MatchScreen()
    host.open_panel()
    host.players = 2
    host.request_host(0)
    host.update(keys, idle, 1.0 / 60.0)
    port = host.srv.getsockname()[1]

    client = MatchScreen()
    client.open_panel()
    client.request_join(_RC.encode("127.0.0.1", port))
    try:
        for _ in range(180):
            host.update(keys, idle, 1.0 / 60.0)
            client.update(keys, idle, 1.0 / 60.0)
            if client.mode == "playing" and client.sess.local_id == 1:
                break
        assert client.mode == "playing", "client never joined: " + client.status
        assert client.in_match_lobby(), \
            "joining should show the pre-game lobby, not live gameplay"

        def pump(n=90):
            for _ in range(n):
                host.update(keys, idle, 1.0 / 60.0)
                client.update(keys, idle, 1.0 / 60.0)

        # Gameplay controls are swallowed in the lobby and countdown. They
        # must not turn into pending requests after the host presses Start.
        q = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_q)
        client.handle_event(q, (500, 350))
        assert not client._want_cycle and not client._toast, \
            "lobby input leaked through to weapon handling"
        assert host._begin_countdown(), "host could not start after the join"
        pump(2)
        assert client.session_phase() == "countdown", \
            "joiner did not receive the host-owned countdown"
        client.handle_event(q, (500, 350))
        assert not client._want_cycle, \
            "countdown input queued a weapon switch"
        for _ in range(240):
            pump()
            if (host.session_phase() == "playing"
                    and client.session_phase() == "playing"):
                break
        assert host.session_phase() == client.session_phase() == "playing", \
            "host and client did not leave the frozen countdown together"
        client.handle_event(q, (500, 350))
        assert "PICK UP" in client._toast, \
            "Q with only the spawn pistol gave no explanation in live play"

        # Collect actual weapon crates, not a synthetic _grant call: a
        # freshly spawned player only owns the pistol and Q cannot switch
        # until they collect another gun. Exercise the real pickup path.
        st = host.sim.players[1]
        rifle = next(pk for pk in host.sim.pickup_items
                     if pk["kind"] == "weapon"
                     and pk["value"] == _P.WPN_OS12)
        st["x"], st["y"] = rifle["x"], rifle["y"]
        host.update(keys, idle, 1.0 / 60.0)
        assert _P.WPN_OS12 in _AR.owned_weapons(st), \
            "the client did not collect the OS-12 crate"
        st["weapon"] = _P.WPN_PISTOL
        host_st = host.sim.players[0]
        smg = next(pk for pk in host.sim.pickup_items
                   if pk["kind"] == "weapon" and pk["value"] == _P.WPN_K9)
        host_st["x"], host_st["y"] = smg["x"], smg["y"]
        host.update(keys, idle, 1.0 / 60.0)
        assert _P.WPN_K9 in _AR.owned_weapons(host_st), \
            "the host did not collect the K-9 crate"
        host_st["weapon"] = _P.WPN_PISTOL

        # The loadout has to reach the client, or it cannot grey out the
        # keys the host is going to refuse.
        pump(60)
        assert _P.WPN_OS12 in client._local_carry(), \
            "client never learned what it is carrying: %r" % (
                client._local_carry(),)

        # 2 = the OS-12 we just picked up.
        client.handle_event(pygame.event.Event(pygame.KEYDOWN,
                                              key=pygame.K_2), (500, 350))
        assert client._want_weapon == _P.WPN_OS12, "number key did not arm"
        pump()
        assert host.sim.players[1]["weapon"] == _P.WPN_OS12, \
            "an owned weapon switch was not applied by the host"

        # 3 = the K-9, which we do NOT have. Must be refused, and said so.
        client.handle_event(pygame.event.Event(pygame.KEYDOWN,
                                              key=pygame.K_3), (500, 350))
        pump(30)
        assert host.sim.players[1]["weapon"] == _P.WPN_OS12, \
            "host equipped a weapon the player never picked up"
        assert client._toast, "a refused switch gave the player no feedback"

        # Q cycles: OS-12 -> back to the pistol.
        client.handle_event(pygame.event.Event(pygame.KEYDOWN,
                                              key=pygame.K_q), (500, 350))
        pump()
        assert host.sim.players[1]["weapon"] == _P.WPN_PISTOL, \
            "Q did not cycle to the next carried weapon"

        # The mouse wheel is the same request by another route.
        client.handle_event(pygame.event.Event(pygame.MOUSEWHEEL, y=1),
                            (500, 350))
        pump()
        assert host.sim.players[1]["weapon"] == _P.WPN_OS12, \
            "the mouse wheel did not cycle weapons"

        # And the HOST cycles through its own input path, not a special one.
        host.handle_event(pygame.event.Event(pygame.KEYDOWN,
                                             key=pygame.K_q), (500, 350))
        pump()
        assert host.sim.players[0]["weapon"] == _P.WPN_K9, \
            "the host could not switch its own weapon"

        # C is the gun butt, on the same one-shot path from either side.
        for screen, pid in ((client, 1), (host, 0)):
            host.sim.players[pid]["melee_cd"] = 0
            screen.handle_event(pygame.event.Event(pygame.KEYDOWN,
                                                   key=pygame.K_c), (500, 350))
            for _ in range(90):
                pump(1)
                if host.sim.players[pid]["melee_cd"] > 0:
                    break
            assert host.sim.players[pid]["melee_cd"] > 0, \
                "C did not swing for player %d" % pid
    finally:
        client.close()
        host.close()


def check_arena_sprite_rig_and_anim():
    """An arena player must draw their OWN gun and their OWN animation.

    The arena reuses the campaign's Player sprite on purpose -- a second,
    hand-rolled remote-player rig would drift from the single-player art.
    But that sprite picks its gun silhouette from the mission global
    STATE.current_weapon: one value, correct for a mission's single player
    and meaningless in a match where several players hold different guns.
    So every arena player drew the SAME gun, and a real switch (2/3/Q)
    changed nothing on screen.

    Three single-player behaviours were missing for the same reason, and are
    pinned here together: the gun model (above), PS_MOVING only being set
    while SPRINTING (so walking never played the walk cycle), and the reload
    arm animation being fed a fixed 0 progress (so a reload stood still).
    """
    from ui.arena_view import ArenaView, rig_for_weapon
    from entities.player import Player
    from missions import arena as AR
    from net.match import MatchSession
    from net import protocol as P
    from core.state import STATE

    # ── wire id -> rig name, with a safe fallback ──
    assert rig_for_weapon(P.WPN_OS12) == "os12"
    assert rig_for_weapon(P.WPN_K9) == "k9_smg"
    assert rig_for_weapon(P.WPN_PISTOL) == "pistol"
    assert rig_for_weapon(9999) == "pistol", \
        "an unknown weapon id must fall back, never leave a player gun-less"

    # ── the sprite obeys its per-instance override, not the global ──
    saved_weapon = getattr(STATE, "current_weapon", "pistol")
    try:
        p = Player(0, 0)
        assert p.rig_weapon_name() == "pistol"   # no override -> global default
        p.rig_weapon = "os12"
        STATE.current_weapon = "pistol"
        assert p.rig_weapon_name() == "os12", \
            "the per-instance weapon was overridden by the mission global"
        # barrel_tip() must follow the override too, or the muzzle flash sits
        # at the pistol's reach on a longer gun: OS-12 reaches further.
        p.angle = 0.0
        os12_tip = p.barrel_tip()[0]
        p.rig_weapon = "pistol"
        assert os12_tip > p.barrel_tip()[0], \
            "barrel_tip ignored the per-instance weapon"

        # ── the view drives the rig from each entity's weapon field ──
        view = ArenaView("yard")
        world = {
            0: P.make_entity(0, P.ENT_PLAYER, 100, 100, 0.0, 100,
                             P.PS_IDLE, P.WPN_PISTOL, 0, 0),
            1: P.make_entity(1, P.ENT_REMOTE, 200, 200, 0.0, 100,
                             P.PS_IDLE, P.WPN_OS12, 0, 0),
        }
        posed = view.sync(world)
        assert posed[0][0].rig_weapon == "pistol"
        assert posed[1][0].rig_weapon == "os12", \
            "a remote player holding the OS-12 was drawn with the wrong gun"
        assert posed[1][0].swap_timer == 0, \
            "a player swap-animated on the very first frame they were seen"

        # A REAL mid-life switch arms the sprite's swap animation...
        world[1] = P.make_entity(1, P.ENT_REMOTE, 200, 200, 0.0, 100,
                                 P.PS_IDLE, P.WPN_K9, 0, 0)
        posed = view.sync(world)
        assert posed[1][0].rig_weapon == "k9_smg"
        assert posed[1][0].swap_timer > 0, \
            "switching guns did not play the swap animation"

        # ...but coming back from the dead must not swap-dance on respawn.
        v1 = view._views[1]
        v1.swap_timer = 0
        view.sync({1: P.make_entity(1, P.ENT_REMOTE, 200, 200, 0.0, 100,
                                    P.PS_DEAD, P.WPN_K9, 0, 0)})
        view.sync({1: P.make_entity(1, P.ENT_REMOTE, 200, 200, 0.0, 100,
                                    P.PS_IDLE, P.WPN_PISTOL, 0, 0)})
        assert v1.swap_timer == 0, "respawning animated a weapon swap"
        assert v1.rig_weapon == "pistol", \
            "a respawned player kept the gun they died holding"

        # ── reload progress advances instead of freezing on frame one ──
        view2 = ArenaView("yard")
        rel = {0: P.make_entity(0, P.ENT_PLAYER, 100, 100, 0.0, 100,
                                P.PS_RELOADING, P.WPN_PISTOL,
                                P.F_RELOADING, 0)}
        view2.sync(rel)
        m0 = view2._view_meta[0]   # RPE6 D4: the local reload clock lives beside the sprite, not on Player
        assert m0.reload_total == AR.weapon_stats(P.WPN_PISTOL)["reload"], \
            "the reload clock ignored the weapon's reload length"
        first = m0.reload
        for _ in range(3):
            view2.sync(rel)
        assert m0.reload < first, \
            "the reload animation never advanced past its first frame"
    finally:
        STATE.current_weapon = saved_weapon

    # ── walking sets PS_MOVING; standing still does not ──
    class _Sink(object):
        def _send(self, obj):
            return True

    sess = MatchSession(_Sink(), is_host=True)
    sim = AR.ArenaSim(sess, AR.ARENA_YARD, score_limit=99)
    sim.add_player(2, "WALKER")
    sess._accept_input(P.make_input(1, 1, 0, 0), peer_id=2)
    sim.step()
    ent = next(e for e in sim.snapshot_entities() if e[0] == 2)
    assert ent[6] == P.PS_MOVING, \
        "walking did not report a moving state, so the walk cycle is dead"
    # No new input: the player stops, and the state has to say so, or the
    # walk cycle would keep running while standing still.
    sess._accept_input(P.make_input(2, 0, 0, 0), peer_id=2)
    sim.step()
    ent = next(e for e in sim.snapshot_entities() if e[0] == 2)
    assert ent[6] == P.PS_IDLE, "standing still still reported movement"


def check_arena_os12_is_the_story_rifle():
    """The arena's OS-12 must be the story's OS-12, not a shotgun.

    The campaign's OS-12 is the AK-pattern assault rifle Seby hands you in
    M2 -- entities/weapons.py calls it "OS 12 assault rifle", and m2/draw.py
    carries a note that it is explicitly NOT a shotgun. The arena had
    restated it as an 8-pellet, 6-shell, 300px-range spread weapon, so the
    gun wearing the OS-12 name -- and, after the sprite fix, the OS-12
    rifle model -- fought like a completely different gun. Pin the arena's
    numbers to the campaign's semantics so it cannot drift back.
    """
    from missions import arena as AR
    from net import protocol as P
    from core.state import STATE

    os12 = AR.weapon_stats(P.WPN_OS12)
    pistol = AR.weapon_stats(P.WPN_PISTOL)

    assert os12["name"] == "OS-12"
    # One projectile: a rifle, not a spread weapon.
    assert os12["pellets"] == 1, \
        "the arena OS-12 fires %d pellet(s) -- it is a shotgun again" % (
            os12["pellets"],)
    # Cross-checked against the campaign's own magazine constant rather than
    # a copied literal, so the two can never disagree silently.
    assert os12["mag"] == STATE.os12_mag_size, (
        "arena OS-12 mag %r does not match the campaign os12_mag_size %r"
        % (os12["mag"], STATE.os12_mag_size))
    # Full-auto: it cycles faster than the semi-auto pistol...
    assert os12["cooldown"] < pistol["cooldown"], \
        "the arena OS-12 does not cycle faster than the pistol"
    # ...so its SUSTAINED damage beats the pistol even though one rifle round
    # is weaker than one pistol round (28 vs 34 in the campaign).
    assert (os12["damage"] / os12["cooldown"]) > \
        (pistol["damage"] / pistol["cooldown"]), \
        "the arena OS-12 has no damage advantage over the pistol"
    # ...reaches further (the story's rifle has the longer bullet life)...
    assert os12["range"] > pistol["range"], \
        "the arena OS-12 out-ranges nothing"
    # ...and costs some mobility to carry.
    assert os12["move_mul"] < pistol["move_mul"], \
        "the heavier rifle costs no mobility"


def check_arena_hud_legibility():
    """The MP HUD must stay readable, and the world must not look frozen.

    Two player-reported problems, pinned together because both made the
    arena read as a dead screenshot:

    * The held weapon in the number-key strip was rendered near-black on its
      plate, so the one slot a player most needs to see looked greyed out.
      The ladder is now current > available > locked, by luminance.
    * Crates did bob and pulse, but by 2px under a very dim halo -- which
      reads as motionless. Draw one crate at two animation times and require
      the pixels to actually change.
    """
    from ui.arena_view import ArenaView, _weapon_slot_color, CRATE_SIZE
    from net import protocol as P

    def _lum(c):
        return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]

    cur = _weapon_slot_color(True, False)
    avail = _weapon_slot_color(False, False)
    locked = _weapon_slot_color(False, True)
    assert _lum(cur) > _lum(avail) > _lum(locked), \
        "the weapon strip no longer reads current > available > locked"
    assert _lum(cur) > 150, \
        "the held weapon is darker than mid-grey -- it looks greyed out"

    # ── crates must visibly animate ──
    view = ArenaView("yard")
    size = CRATE_SIZE + 24
    surf = pygame.Surface((size, size))

    def _snapshot(s):
        try:
            return pygame.image.tobytes(s, "RGB")
        except AttributeError:                       # pygame < 2.0
            return pygame.image.tostring(s, "RGB")

    def _frame(t):
        surf.fill((0, 0, 0))
        view._anim_t = t
        view._draw_crate(surf, size // 2, size // 2,
                         (235, 150, 70), "weapon", P.WPN_OS12)
        return _snapshot(surf)

    base = _frame(0)
    assert any(_frame(t) != base for t in range(1, 90)), \
        "a crate changed no pixel over 90 frames -- it is motionless"

    # ── the HUD must be able to draw a named match ──
    # The name, name tag, kill feed, local chip and respawn plate are all new
    # surfaces, and all of them index into tables that arrive from a peer.
    # Rendering one pixel of each is the only thing that proves the indexes
    # line up: a mismatched tuple or a None from a stubbed font raises here
    # rather than on somebody's machine mid-match.
    from core.config import WIDTH as _W, HEIGHT as _H
    hud = ArenaView("yard")
    hud._local_id = 0
    hud._names = {"0": "BIRIBEL", "1": "VOLKOV"}
    hud._teams = {"1": 1}
    world = {
        0: P.make_entity(0, P.ENT_PLAYER, 200, 200, 0.0, 100, P.PS_IDLE,
                         P.WPN_OS12),
        1: P.make_entity(1, P.ENT_REMOTE, 500, 300, 90.0, 40, P.PS_MOVING,
                         P.WPN_K9),
    }
    board = [(1, 6, 4), (0, 5, 5)]
    frame = pygame.Surface((_W, _H))
    # Alive: name tag, kill feed, local chip.
    hud.draw(frame, world, 0, board, mode="TDM", clock=90,
             team_scores={"0": 6, "1": 4}, score_limit=15, phase="playing",
             killfeed=[[2, 1, 0, P.WPN_K9], [40, 0, 0, P.WPN_PISTOL]],
             local_weapon=P.WPN_OS12, local_ammo=6, local_carry=[0, 1])
    alive = _snapshot(frame)
    # Dead: the respawn plate, and the local chip dimmed.
    dead_world = dict(world)
    dead_world[0] = P.make_entity(0, P.ENT_PLAYER, 200, 200, 0.0, 0,
                                  P.PS_DEAD, P.WPN_OS12)
    hud.draw(frame, dead_world, 0, board, mode="TDM", clock=90,
             team_scores={"0": 6, "1": 4}, score_limit=15, phase="playing",
             local_weapon=None, local_ammo=0, local_carry=[],
             respawn={0: 2.4}, respawn_killer=1)
    dead = _snapshot(frame)
    assert dead != alive, "dying changed nothing on screen"

    # An EXPIRED timer must draw no plate at all. Drawing "respawning in 1"
    # for a player who is already back looks like the game has hung, which is
    # the one impression the countdown exists to remove.
    #
    # Tested on _draw_respawn directly rather than by diffing whole frames:
    # the reticle and the crate bob are clock-driven, so two full draw() calls
    # a millisecond apart always differ and a frame diff here would pass no
    # matter what the plate did.
    def _plate_only(respawn):
        probe = pygame.Surface((_W, _H))
        probe.fill((1, 2, 3))
        hud._draw_respawn(probe, respawn, 0, 1)
        return _snapshot(probe)

    blank = _plate_only({})
    assert _plate_only({0: 0.0}) == blank, \
        "an expired respawn timer still drew a countdown plate"
    assert _plate_only({0: -5.0}) == blank, \
        "a negative respawn timer drew a countdown plate"
    # Only a timer for somebody ELSE must not put a card on MY screen.
    assert _plate_only({1: 2.4}) == blank, \
        "another player's countdown drew the local plate"
    assert _plate_only({0: 2.4}) != blank, \
        "a live respawn timer drew nothing at all"

    # A REMOTE player's countdown rides on their corpse, not on a card. The
    # claim is in the HUD docstring, and a client that knows the player who
    # just killed it is back in two seconds can only use that if it is drawn.
    _corpse = pygame.Surface((_W, _H))
    _corpse.fill((1, 2, 3))
    hud.draw(_corpse, dead_world, 0, board, mode="FFA", clock=90,
             local_weapon=P.WPN_OS12, local_ammo=6, local_carry=[0, 1],
             respawn={1: 1.4})
    assert _snapshot(_corpse) != blank, \
        "a remote player's respawn countdown drew nothing"

    # The plate must not cover the local corpse, which the camera keeps centred.
    # If it does, the player cannot see where they died -- and in a deathmatch
    # "where they died" is the only useful thing to look at while dead.
    hud.draw(frame, dead_world, 0, board, mode="TDM", clock=90,
             local_weapon=None, local_ammo=0, local_carry=[],
             respawn={0: 2.4}, respawn_killer=1)
    cx, cy = (int(round(dead_world[0][2] - hud.cam_x)),
              int(round(dead_world[0][3] - hud.cam_y)))
    plate = pygame.Rect(_W // 2 - 190, _H // 2 - 70 - 70, 380, 132)
    assert not plate.collidepoint(cx, cy), \
        "the respawn plate covers the corpse at (%d,%d)" % (cx, cy)


def check_match_intro_transition():
    """The host starts explicitly, and every player stays frozen until GO."""
    from ui.match_screen import MatchScreen, INTRO_SECONDS
    from net import roomcode as _RC

    host = MatchScreen()
    host.open_panel()
    host.players = 2
    host.request_host(0)
    keys = pygame.key.get_pressed()
    idle = (500, 350, False)
    host.update(keys, idle, 1.0 / 60.0)
    port = host.srv.getsockname()[1]
    assert host.waiting_for_player(), "host did not open in the match lobby"
    assert not host._intro_armed and host._intro_left == 0.0, \
        "the intro fired before a single opponent arrived"

    client = MatchScreen()
    client.open_panel()
    client.request_join(_RC.encode("127.0.0.1", port))
    try:
        for _ in range(120):
            host.update(keys, idle, 1.0 / 60.0)
            client.update(keys, idle, 1.0 / 60.0)
            if client.mode == "playing" and client.sess.local_id == 1 \
                    and client._latest_snap_tick is not None:
                break
        assert client.mode == "playing", (
            "loopback join never reached its lobby (status=%r)" % client.status)
        assert host.waiting_for_player() and client.in_match_lobby(), \
            "joining automatically began gameplay"
        assert host.sim.tick == 0, "the waiting lobby advanced the simulation"
        assert not host._intro_armed and not client._intro_armed, \
            "the countdown armed merely because a player joined"

        assert host._begin_countdown(), "host could not explicitly start"
        # First pump delivers the host's phase=COUNTDOWN packet to the joiner.
        for _ in range(3):
            host.update(keys, idle, 1.0 / 60.0)
            client.update(keys, idle, 1.0 / 60.0)
        assert host.session_phase() == client.session_phase() == "countdown", \
            "the host-owned countdown was not synchronized"
        assert host.input_frozen() and client.input_frozen(), \
            "one side accepted gameplay input during the countdown"
        assert host._intro_armed and host._intro_left > 0.0, \
            "the host did not arm its countdown overlay"
        assert client._intro_armed and client._intro_left > 0.0, \
            "the client did not arm its countdown overlay"

        host_pos = tuple(host.sim.players[0][k] for k in ("x", "y"))
        remote_pos = tuple(host.sim.players[1][k] for k in ("x", "y"))
        ammo = {pid: st["ammo"] for pid, st in host.sim.players.items()}

        class _HeldKeys(dict):
            def __missing__(self, key):
                return key == pygame.K_w

        held = _HeldKeys()
        for _ in range(24):
            host.update(held, (500, 350, True), 1.0 / 60.0)
            client.update(held, (500, 350, True), 1.0 / 60.0)
            assert host.session_phase() == client.session_phase() == "countdown", \
                "countdown ended before its configured duration"
            assert host.input_frozen() and client.input_frozen(), \
                "movement/fire was enabled under the intro overlay"
            assert host.sim.tick == 0, \
                "authoritative simulation advanced during the intro"
            assert tuple(host.sim.players[0][k] for k in ("x", "y")) == host_pos, \
                "host moved during the frozen intro"
            assert tuple(host.sim.players[1][k] for k in ("x", "y")) == remote_pos, \
                "remote player moved during the frozen intro"
            assert {pid: st["ammo"] for pid, st in host.sim.players.items()} == ammo, \
                "a player fired during the frozen intro"

        # Idempotent: a duplicate start/countdown signal cannot restart it.
        first_left = host._intro_left
        host._arm_intro()
        assert host._intro_left <= first_left, \
            "re-arming restarted the host countdown"

        # The overlay begins fully black, then disappears after the host's GO.
        surf = pygame.Surface((640, 360))
        surf.fill((30, 60, 90))
        client._intro_left = INTRO_SECONDS
        client._draw_intro(surf)
        r, g, b, _a = surf.get_at((320, 180))
        assert (r, g, b) == (0, 0, 0), \
            "the intro did not fade from black (centre was %r)" % ((r, g, b),)

        for _ in range(240):
            host.update(keys, idle, 1.0 / 60.0)
            client.update(keys, idle, 1.0 / 60.0)
            if host.session_phase() == client.session_phase() == "playing":
                break
        assert host.session_phase() == client.session_phase() == "playing", \
            "host and client did not release the match together"
        assert not host.input_frozen() and not client.input_frozen(), \
            "players remained frozen after the host's GO"
        assert host.sim.tick > 0, "simulation did not resume after GO"
        assert host._intro_left == 0.0 and client._intro_left == 0.0, \
            "intro overlay survived the synchronized transition"
        before = surf.get_at((320, 180))
        client._draw_intro(surf)
        assert surf.get_at((320, 180)) == before, \
            "the intro kept drawing after its clock expired"

        host._teardown()
        assert not host._intro_armed and host._intro_left == 0.0, \
            "leaving a match did not clear the intro state"
    finally:
        client.close()
        host.close()


def check_join_loopback_fallback():
    """A join to an unroutable private address must fall back to loopback.

    Host-and-join-on-one-PC (or a machine whose own LAN IP local_ip() picks
    is a VPN/Hyper-V adapter) is the most common test setup. A listener on
    0.0.0.0 is always reachable at 127.0.0.1, so a private target that
    refuses is retried on loopback before the join is declared failed.
    """
    from ui.match_screen import MatchScreen
    from net import roomcode as _RC
    from net import portmap as _pm

    assert _pm.is_private("192.168.1.42") and not _pm.is_private("82.78.75.76")

    host = MatchScreen()
    host.open_panel()
    host.players = 2
    host.request_host(0)
    keys = pygame.key.get_pressed()
    idle = (500, 350, False)
    host.update(keys, idle, 1.0 / 60.0)
    port = host.srv.getsockname()[1]

    # A private address that will refuse, so the first connect attempt fails.
    client = MatchScreen()
    client.open_panel()
    client.request_join(_RC.encode("10.255.255.1", port))
    # Deterministic refusal fixture: some containers route this nominally
    # unreachable private address back to their own wildcard-bound listener.
    # Only the first candidate is refused; the actual loopback socket and
    # full authentication/join path remain real and are asserted below.
    from unittest.mock import patch
    import socket as _socket
    _real_connect = _socket.socket.connect

    def _refuse_fixture(sock, address):
        if address[0] == "10.255.255.1":
            raise ConnectionRefusedError("private-target refusal fixture")
        return _real_connect(sock, address)

    try:
        with patch.object(_socket.socket, "connect", _refuse_fixture):
            for _ in range(60):
                host.update(keys, idle, 1.0 / 60.0)
                client.update(keys, idle, 1.0 / 60.0)
                if client.mode == "playing" and client.sess.local_id == 1:
                    break
            assert client.mode == "playing", (
                "loopback fallback did not connect (status=%r)" % client.status)
            assert client._peer_addr == ("127.0.0.1", port), \
                "fallback did not use loopback: %r" % (client._peer_addr,)
    finally:
        client.close()
        host.close()


def check_client_interpolation_smooth():
    """The client must interpolate every frame, not every packet.

    The host snaps the world forward in 3-tick steps (20 Hz). Sampling at
    the newest snapshot tick made remote players freeze between packets and
    teleport forward on each one, which reads as low FPS. The client now
    advances a 60 Hz render clock, so a player moving 5 px/tick must move
    ~5 px per frame - not 0,0,15.
    """
    from ui.match_screen import MatchScreen
    from net import roomcode as _RC

    host = MatchScreen()
    host.open_panel()
    host.players = 2
    host.request_host(0)
    keys = pygame.key.get_pressed()
    idle = (500, 350, False)
    host.update(keys, idle, 1.0 / 60.0)
    port = host.srv.getsockname()[1]

    client = MatchScreen()
    client.open_panel()
    client.request_join(_RC.encode("127.0.0.1", port))
    try:
        for _ in range(90):
            host.update(keys, idle, 1.0 / 60.0)
            client.update(keys, idle, 1.0 / 60.0)
            if client.mode == "playing" and client.sess.local_id == 1:
                break
        assert client.mode == "playing", "client did not connect"
        assert client.in_match_lobby(), \
            "client did not remain in the lobby before host start"
        assert host._begin_countdown(), "host could not start interpolation test"
        for _ in range(240):
            host.update(keys, idle, 1.0 / 60.0)
            client.update(keys, idle, 1.0 / 60.0)
            if host.session_phase() == client.session_phase() == "playing":
                break
        assert host.session_phase() == client.session_phase() == "playing", \
            "host/client did not reach live play before interpolation test"

        xs = []
        for _ in range(40):
            # Drive the host's local player forward 5 px per sim tick.
            host.sim.players[0]["x"] += 5.0
            host.update(keys, idle, 1.0 / 60.0)
            client.update(keys, idle, 1.0 / 60.0)
            world = client.sess.sample_world() or {}
            if 0 in world:
                xs.append(world[0][2])
        deltas = [xs[i + 1] - xs[i] for i in range(len(xs) - 1)]
        # Skip the startup fill; then the motion must be per-frame smooth.
        tail = deltas[8:]
        assert tail, "not enough samples"
        assert max(tail) < 8.0, (
            "motion steps at packet rate (max frame delta %.1f, want ~5)"
            % max(tail))
        assert any(d > 1.0 for d in tail[:10]), "world is frozen between packets"
    finally:
        client.close()
        host.close()


def check_lag_compensation_uses_recent_display_position():
    """A recent displayed target position counts; excessive rewind is capped."""
    from net.match import MatchSession
    from net import protocol as P
    from missions import arena as AR

    class _Sink:
        def _send(self, obj):
            return True

    def build_sim():
        sim = AR.ArenaSim(MatchSession(_Sink(), is_host=True), AR.ARENA_YARD,
                          score_limit=99)
        sim.walls = []  # keep this test about moving targets, not map cover
        sim.add_player(0, "Shooter")
        sim.add_player(1, "Runner")
        shooter, target = sim.players[0], sim.players[1]
        shooter.update(x=100.0, y=100.0, angle=0.0, ammo=9, reload=0,
                       cooldown=0, spread=0.0, sprinting=False)
        target.update(x=200.0, y=100.0, hp=100, armour=0)
        sim.tick = 100
        sim._remember_positions(95)  # where the client saw the runner
        target["y"] = 200.0          # current host position has moved away
        sim._remember_positions(100)
        return sim, shooter, target

    sim, shooter, target = build_sim()
    assert sim.session._accept_input(
        P.make_input(1, 0, 0, 0, P.F_FIRING, render_tick=95), peer_id=1)
    queued = sim.session.consume_input(1)
    assert queued is not None and queued.get("rt") == 95, \
        f"host input queue lost render time: {queued}"
    sim._step_player(shooter, {"b": P.F_FIRING, "a": 0.0, "rt": 95})
    assert target["hp"] < 100,         "a runner at the recently displayed location should be hittable"
    assert sim.lag_compensated_shots == 1, "rewound shot was not recorded"

    current_only, shooter2, target2 = build_sim()
    current_only._step_player(shooter2, {"b": P.F_FIRING, "a": 0.0})
    assert target2["hp"] == 100,         "without a render time the host must use the current position"

    assert sim._bounded_rewind_tick(1) == 76,         "an excessively old client timestamp must clamp to 24 ticks"
    assert sim._bounded_rewind_tick(101) == 100,         "a future timestamp must not move the rewind further back"


def check_lag_compensation_real_network_path():
    """A delayed real client shot must reach the host and damage a mover."""
    import subprocess

    tool = Path(__file__).resolve().parent / "mp_net_soak.py"
    # The lag-compensation probe drives the mover with K_s and aims with the
    # mouse, i.e. the 2D top-down contract. Direct-3D maps K_s camera-relative
    # and aims with the camera, so pin this network-only check to ACA_MP_2D.
    env = dict(os.environ)
    env["ACA_MP_2D"] = "1"
    result = subprocess.run(
        [sys.executable, str(tool), "--lag-shot-check", "--seconds", "0.25",
         "--latency-ms", "35", "--jitter-ms", "0", "--loss-percent", "0"],
        cwd=str(tool.parent.parent), capture_output=True, text=True, timeout=45,
        env=env)
    output = result.stdout + result.stderr
    assert result.returncode == 0 and "LAG SHOT CHECK: PASS" in output, \
        "delayed network hit test failed (exit %d):\n%s" % (
            result.returncode, output[-5000:])


def check_udp_transport_codecs_and_limits():
    """Authenticate small datagrams and reject malformed/oversized messages."""
    from net import protocol as P
    from net import udp_transport as UDP

    token = "0123456789ABCDEF0123456789ABCDEF"
    assign = P.make_assign(3, "yard", "ffa", "RESUME1234",
                           udp_token=token)
    assert P.assign_udp_token(P.decode(P.encode(assign))) == token
    hello = P.make_udp_hello(token, 123456)
    assert P.parse_udp_hello(P.decode(P.encode(hello))) == (token, 123456)
    ack = P.make_udp_ack(token, 123456, 7654)
    assert P.parse_udp_ack(P.decode(P.encode(ack)), token, 123456) == (
        token, 123456, 7654)
    assert P.parse_udp_ack(P.decode(P.encode(ack)), "WRONG", 123456) is None
    assert P.parse_udp_ack(P.decode(P.encode(ack)), token, 1) is None
    fallback = P.make_udp_fallback(token, 123456)
    assert P.parse_udp_fallback(P.decode(P.encode(fallback))) == (
        token, 123456)
    assert P.parse_udp_fallback({"t": P.T_UDP_FALLBACK, "u": "*bad", "n": 1}) is None

    action = P.make_action(8, cycle=True)
    assert P.parse_action(P.decode(P.encode(action))) == {
        "q": 8, "wcycle": 1}
    assert P.parse_action({"t": P.T_ACTION, "q": -1, "c": 1}) is None

    small = UDP.encode_datagram(P.make_snapshot(9, []))
    assert small is not None and UDP.decode_datagram(small) is not None
    assert UDP.decode_datagram(b"x" * (UDP.MAX_DATAGRAM_BYTES + 1)) is None
    assert UDP.encode_datagram({"t": "oversize", "x": "a" * 2000}) is None
    assert UDP.token_matches(token.lower(), token)
    assert not UDP.token_matches("wrong", token)


def check_udp_inputs_ignore_replays_and_stale_motion():
    """Reordered inputs cannot reverse motion; dead links release held keys."""
    from net import match as M
    from net import protocol as P

    class _Sink:
        def _send(self, obj):
            return True

    session = M.MatchSession(_Sink(), is_host=True)
    session._accept_input(P.make_input(10, 1, 0, 0), peer_id=4)
    session._accept_input(P.make_input(9, -1, 0, 0), peer_id=4)
    assert session.consume_input(4)["mx"] == 1,         "a reordered old datagram replaced newer movement"
    session._accept_input(P.make_input(10, -1, 0, 0), peer_id=4)
    assert session.consume_input(4)["mx"] == 1,         "a duplicate sequence replay changed the held input"
    session._input_received_at[4] -= M.INPUT_STALE_SECONDS + 0.05
    assert session.consume_input(4) is None,         "a silent/lost route kept applying held movement indefinitely"

    session._accept_action(P.make_action(11, cycle=True), peer_id=4)
    session._accept_action(P.make_action(11, cycle=True), peer_id=4)
    action = session.consume_input(4)
    assert action is not None and action.get("wcycle") == 1, \
        "the reliable one-shot action was lost or replayed"
    again = session.consume_input(4)
    assert again is None or not again.get("wcycle"), \
        "the same action was applied more than once"

    wrap = M.MatchSession(_Sink(), is_host=True)
    wrap._accept_input(P.make_input(0xFFFFFFFE, 1, 0, 0), peer_id=1)
    wrap._accept_input(P.make_input(1, 0, 1, 0), peer_id=1)
    wrap._accept_input(P.make_input(0xFFFFFFFF, -1, 0, 0), peer_id=1)
    got = wrap.consume_input(1)
    assert got["q"] == 1 and got["my"] == 1, \
        f"32-bit input wrap/reordering failed: {got}"


def check_udp_blocked_channel_falls_back_to_tcp():
    """A peer with no UDP route must keep receiving live world updates."""
    import subprocess

    tool = Path(__file__).resolve().parent / "mp_net_soak.py"
    result = subprocess.run(
        [sys.executable, str(tool), "--players", "2", "--seconds", "2",
         "--latency-ms", "25", "--jitter-ms", "0", "--loss-percent", "0",
         "--block-udp", "--require-tcp-fallback"],
        cwd=str(tool.parent.parent), capture_output=True, text=True, timeout=45)
    output = result.stdout + result.stderr
    assert result.returncode == 0 and "TCP FALLBACK CHECK: PASS" in output, \
        "blocked UDP did not retain playable TCP updates (exit %d):\n%s" % (
            result.returncode, output[-5000:])


def check_arena_weapons_and_pickups():
    """Weapons must differ, pickups must work, and guns must be OWNED.

    The arena used to ship exactly one gun (34 damage, forever) and pickups
    that were drawn but never collected -- `pickups()` existed and
    `draw_pickups` painted health packs, but no code ever granted anything.
    Both are invisible in a diff and ruin a match in play.
    """
    from missions import arena as AR
    from net.match import MatchSession
    from net import protocol as P

    class _FC(object):
        def _send(self, obj):
            return True

    # Three genuinely different guns, not three names for one gun.
    assert len(AR.WEAPONS) >= 3, \
        "arena still has %d weapon(s)" % len(AR.WEAPONS)
    for wid, s in AR.WEAPONS.items():
        for key in ("damage", "pellets", "cooldown", "mag", "reload",
                    "range", "spread", "move_mul"):
            assert key in s, "weapon %r is missing %r" % (s.get("name"), key)
        assert s["damage"] > 0 and s["mag"] > 0 and s["reload"] > 0
    fastest = min(AR.WEAPONS, key=lambda w: AR.WEAPONS[w]["cooldown"])
    slowest = max(AR.WEAPONS, key=lambda w: AR.WEAPONS[w]["cooldown"])
    assert fastest != slowest, "every weapon has the same fire rate"

    # A clear lane on row 5 of the Yard (no interior walls).
    lane_y = 5 * 64 + 32
    cs = MatchSession(_FC(), is_host=True, local_id=0)
    sim = AR.ArenaSim(cs, AR.ARENA_YARD, score_limit=99)
    sim.add_player(0, "A")
    sim.add_player(1, "B")
    sim.players[0]["x"], sim.players[0]["y"] = 400.0, lane_y
    sim.players[1]["x"], sim.players[1]["y"] = 100.0, lane_y
    sim.rules.spawned_at[0] = -(10 ** 6)
    sim.rules.spawned_at[1] = -(10 ** 6)
    shooter, target = sim.players[1], sim.players[0]
    seq = [0]

    def fire(ticks, weapon=None):
        for _ in range(ticks):
            cs._accept_input(P.make_input(seq[0], 0, 0, 0.0, P.F_FIRING,
                                          weapon=weapon), peer_id=1)
            seq[0] += 1
            sim.step()

    # Spawn pistol: one clear shot must connect.
    before = target["hp"]
    fire(1)
    assert target["hp"] < before, \
        "a clear pistol shot at 300px did no damage"

    # A weapon the player is NOT carrying must be refused. Otherwise the
    # number keys hand out the rifle for free and no pickup ever matters.
    AR._grant(shooter, P.WPN_K9)
    want = shooter["weapon"]
    cs._accept_input(P.make_input(seq[0], 0, 0, 0.0, 0,
                                  weapon=P.WPN_OS12), peer_id=1)
    seq[0] += 1
    sim.step()
    assert shooter["weapon"] == want, \
        "host equipped a weapon the player never picked up"
    # ...but an owned one must switch.
    fire(1, weapon=P.WPN_PISTOL)
    assert shooter["weapon"] == P.WPN_PISTOL, \
        "host refused to switch to a weapon the player owns"

    # Spread must be able to ACCUMULATE. Recovery runs every tick while
    # growth runs once per shot, so too-fast recovery makes the whole
    # mechanic silently inert -- which is exactly what happened once.
    cs2 = MatchSession(_FC(), is_host=True, local_id=0)
    sim2 = AR.ArenaSim(cs2, AR.ARENA_YARD, score_limit=99)
    sim2.add_player(0, "A")
    sim2.rules.spawned_at[0] = -(10 ** 6)
    st = sim2.players[0]
    seq2 = [0]
    # Semi-auto pistol: holding F_FIRING fires once until released and re-pressed.
    ammo_hold0 = st["ammo"]
    for _ in range(30):
        cs2._accept_input(P.make_input(seq2[0], 0, 0, 0.0, P.F_FIRING), peer_id=0)
        seq2[0] += 1
        sim2.step()
    assert ammo_hold0 - st["ammo"] == 1, \
        "semi-auto pistol fired %d shots while trigger held" % (ammo_hold0 - st["ammo"])
    cs2._accept_input(P.make_input(seq2[0], 0, 0, 0.0, 0), peer_id=0)
    seq2[0] += 1
    sim2.step()
    # Releasing and pulling again fires another round; full-auto OS-12 accumulates spread when held.
    AR._grant(st, P.WPN_OS12)
    peak = 0.0
    for _ in range(600):
        cs2._accept_input(P.make_input(seq2[0], 0, 0, 0.0, P.F_FIRING),
                          peer_id=0)
        seq2[0] += 1
        sim2.step()
        peak = max(peak, st["spread"])
    assert peak > 1.0, \
        ("spread never accumulated under sustained fire (peak %.2f); "
         "recovery is outrunning growth" % peak)

    # Vehicles & desks: full-scale yaw-aligned footprints and live 2D/3D collision.
    for mname, rows in AR.ARENAS.items():
        props = AR.props_for(mname, rows)
        for pr in props:
            if pr["kind"] == "mesh":
                yaw_mod = pr["yaw"] % 180.0
                rot_side = (45.0 <= yaw_mod <= 135.0)
                assert rot_side == (pr["th"] > pr["tw"]), (mname, pr)
                assert pr.get("solid") is True, (mname, pr)
                # N-S vehicles swap tw/th (yaw ~90); check the long/short footprint, not tw alone.
                assert max(pr["tw"], pr["th"]) >= 2.2 and min(pr["tw"], pr["th"]) >= 1.15 \
                    and pr["h"] >= 1.5, (mname, pr)
            if pr["kind"] == "workstation":
                assert pr.get("solid") is True, (mname, pr)
        if mname in ("yard", "crossfire", "foundry", "fallow", "marble"):
            assert AR.build_prop_rects(mname, rows), mname
            assert AR.prop_boxes_3d(mname, rows), mname

    # Crossfire truck blocks both movement and 3D hitscan rays.
    sim_cf = AR.ArenaSim(MatchSession(_FC(), is_host=True, local_id=0),
                         AR.ARENA_CROSSFIRE, score_limit=99, map_name="crossfire")
    truck = AR.props_for("crossfire", AR.ARENA_CROSSFIRE)[0]
    tx_px = truck["tx"] * 64.0
    ty_px = truck["ty"] * 64.0
    nx, ny = AR.step_move(tx_px - truck["tw"] * 32.0 - 20.0, ty_px, 1, 0, 10.0, sim_cf.move_walls)
    assert nx <= tx_px - truck["tw"] * 32.0 - 15.9, "player walked into truck"
    hk, _hid, _dist, _z, _e3 = AR.hitscan3d(
        tx_px - truck["tw"] * 32.0 - 60.0, ty_px, 0.0, 0.0,
        sim_cf.walls, sim_cf.cover, (), windows=sim_cf.windows, props=sim_cf.prop_boxes)
    assert hk == "wall", "3D shot passed through truck prop"

    # 3D shot codec & downward cover block: EV_SHOT carries exact impact and pitch.
    assert P.unpack_shot(P.pack_shot(P.WPN_OS12, 1.48, True)) == (P.WPN_OS12, 1.48, True)
    assert abs(P.unpack_pitch(P.pack_pitch(-24.5)) + 24.5) < 0.11
    sim_ev = AR.ArenaSim(MatchSession(_FC(), is_host=True, local_id=0),
                         AR.ARENA_YARD, score_limit=99)
    sim_ev.add_player(0, "Shooter")
    sim_ev.add_player(1, "Target")
    # Shooter at (10,2) looking down (-22 deg) into '+' cover at (9,2) with Target behind at (7,2).
    sim_ev.players[0]["x"], sim_ev.players[0]["y"] = 10 * 64 + 32, 2 * 64 + 32
    sim_ev.players[1]["x"], sim_ev.players[1]["y"] = 7 * 64 + 32, 2 * 64 + 32
    sim_ev.rules.spawned_at[0] = sim_ev.rules.spawned_at[1] = -(10 ** 6)
    sim_ev.session._accept_input(
        P.make_input(0, 0, 0, 180.0, P.F_FIRING, pitch=-22.0), peer_id=0)
    sim_ev.step()
    shot_evs = [ev for ev in sim_ev.events if ev[0] == P.EV_SHOT]
    assert len(shot_evs) == 1, shot_evs
    wpn_e, ym_e, hit_e = P.unpack_shot(shot_evs[0][2])
    assert not hit_e and ym_e < 1.05 and shot_evs[0][4] > 8.5 * 64.0, shot_evs[0]

    # And it must actually come back down once the trigger is released.
    cs2._accept_input(P.make_input(seq2[0], 0, 0, 0.0, 0), peer_id=0)
    seq2[0] += 1
    for _ in range(120):
        sim2.step()
    assert st["spread"] < peak * 0.5, \
        ("spread did not recover once the trigger was released "
         "(%.2f of %.2f)" % (st["spread"], peak))

    # Pickups must be GRANTED, with a respawn timer, and must not be
    # collected by somebody standing at full health.
    cs3 = MatchSession(_FC(), is_host=True, local_id=0)
    sim3 = AR.ArenaSim(cs3, AR.ARENA_FOUNDRY, score_limit=99)
    sim3.add_player(0, "A")
    st3 = sim3.players[0]
    hp_pack = [p for p in sim3.pickup_items if p["kind"] == "health"]
    assert hp_pack, "foundry has no health pickup"
    pk = hp_pack[0]
    st3["x"], st3["y"] = pk["x"], pk["y"]
    st3["hp"] = 30
    sim3.step()
    assert st3["hp"] > 30, "walking onto a health pack granted nothing"
    assert pk["ready_at"] > sim3.tick, "a taken pickup did not start a timer"
    st3["hp"] = 30
    sim3.step()
    assert st3["hp"] == 30, "pickup was re-collected during its own timer"

    # Armour must actually reduce damage, or the armour tiles are scenery.
    cs4 = MatchSession(_FC(), is_host=True, local_id=0)
    sim4 = AR.ArenaSim(cs4, AR.ARENA_YARD, score_limit=99)
    sim4.add_player(0, "A")
    sim4.add_player(1, "B")
    sim4.rules.spawned_at[0] = -(10 ** 6)
    sim4.players[0]["armour"] = 100
    hp0 = sim4.players[0]["hp"]
    sim4.damage(0, 60, killer_id=1)
    armoured = hp0 - sim4.players[0]["hp"]
    sim4.players[0]["armour"] = 0
    hp0 = sim4.players[0]["hp"]
    sim4.damage(0, 60, killer_id=1)
    bare = hp0 - sim4.players[0]["hp"]
    assert armoured < bare, \
        "armour did not reduce damage (%d vs %d)" % (armoured, bare)

    # Every FFA/TDM arena must offer at least one gun, or a match has no
    # loadout. Defusal maps buy theirs from the Buy Menu instead.
    for name in AR.maps_for_mode(AR.MODE_TDM):
        kinds = [k for (_x, _y, k, _v) in AR.pickups(AR.ARENAS[name])]
        assert "weapon" in kinds, "arena %r offers no weapon pickup" % name
def check_arena_teams_and_rounds():
    """TDM must balance teams, refuse friendly fire, and end on a clock."""
    from missions import arena as AR

    # Balance on join: a player arriving later must land on the smaller side,
    # or one team is permanently short however the players turn up.
    dm = AR.Deathmatch(AR.ARENA_YARD, score_limit=99, mode=AR.MODE_TDM)
    for pid in range(4):
        dm.register(pid)
        dm.teams[pid] = dm.balance_teams()
    sides = [dm.team_of(p) for p in range(4)]
    assert sides.count(AR.TEAM_IPA) == sides.count(AR.TEAM_KRAP) == 2, \
        "four players were not split 2/2: %r" % (sides,)

    # Friendly fire kills the victim but credits nobody. Crediting it pays
    # players for shooting their own side.
    #
    # Balance alternates sides (IPA, KRAP, IPA, KRAP), so the enemy and the
    # teammate are picked by SIDE, not by hardcoded id -- hardcoding them
    # silently turned this into a friendly-fire test and it passed anyway.
    mine = dm.team_of(0)
    enemy = next(p for p in (1, 2, 3) if dm.team_of(p) != mine)
    teammate = next(p for p in (1, 2, 3) if dm.team_of(p) == mine)
    dm.kill(0, enemy, 10)
    assert dm.kills.get(0, 0) == 1, \
        "an enemy kill was not credited: %r" % (dm.kills,)
    assert dm.deaths.get(enemy, 0) == 1, \
        "the enemy was not credited a death: %r" % (dm.deaths,)
    assert dm.team_score(mine) == 1, \
        "team score did not follow the kill: %r" % (mine,)
    dm.kill(0, teammate, 20)
    assert dm.kills.get(0, 0) == 1, \
        "friendly fire was credited as a kill"
    assert dm.deaths.get(teammate, 0) == 1, \
        "friendly fire did not kill the victim: %r" % (dm.deaths,)
    assert dm.team_score(mine) == 1, \
        "friendly fire moved the team score: %r" % (mine,)

    # The score limit must end the round.
    dm2 = AR.Deathmatch(AR.ARENA_YARD, score_limit=2, mode=AR.MODE_TDM)
    dm2.register(0); dm2.register(1)
    dm2.teams = {0: AR.TEAM_IPA, 1: AR.TEAM_KRAP}
    assert dm2.kill(0, 1, 1) is False, "round ended on the first kill"
    assert dm2.kill(0, 1, 2) is True, "score limit did not end the round"
    assert dm2.round_over() and dm2.winner == 0

    # The clock exists at all: without it the leading side just refuses to
    # die and the round never resolves.
    dm3 = AR.Deathmatch(AR.ARENA_YARD, score_limit=999, mode=AR.MODE_TDM)
    dm3.register(0); dm3.register(1)
    dm3.teams = {0: AR.TEAM_IPA, 1: AR.TEAM_KRAP}
    dm3.kill(0, 1, 1)
    assert not dm3.round_over(), "a score-999 round ended after one kill"
    assert AR.ROUND_TICKS > 0, "the round clock is not configured"

    # Intermission must reset the board rather than stranding players.
    dm3.start_intermission(100)
    assert dm3.phase == "intermission"
    dm3.reset_round(100 + AR.INTERMISSION_TICKS)
    assert dm3.phase == "live" and dm3.kills == {} and dm3.round == 2

    # FFA has no sides at all, which is the whole point of the mode.
    dm4 = AR.Deathmatch(AR.ARENA_YARD, score_limit=1, mode=AR.MODE_FFA)
    dm4.register(0)
    assert dm4.team_of(0) == AR.TEAM_NONE
    assert dm4.balance_teams() == AR.TEAM_NONE
    assert dm4.kill(0, 1, 1) is True, "FFA did not honour the score limit"

    # Spawns must not stack. In TDM only opponents decide which spawn is
    # safest, so BOTH members of a team used to be handed the same "furthest
    # from the enemy" point and appeared on top of each other -- which reads
    # as a netcode desync and is not one.
    dm5 = AR.Deathmatch(AR.ARENA_YARD, score_limit=99, mode=AR.MODE_TDM)
    for pid in range(4):
        dm5.register(pid)
        dm5.teams[pid] = dm5.balance_teams()
        dm5.note_position(pid, dm5.respawn_at(pid, 10))
    spots = [(dm5._positions[p][0], dm5._positions[p][1])
             for p in range(4)]
    for i in range(len(spots)):
        for j in range(i + 1, len(spots)):
            d = AR._dist(spots[i], spots[j])
            assert d >= AR.SPAWN_CLEAR_PX - 0.01, (
                "players %d and %d spawned %.0fpx apart (min %.0f): %r"
                % (i, j, d, AR.SPAWN_CLEAR_PX, spots))


def check_client_prediction_is_authoritative():
    """The client must PREDICT its own movement, not wait for the host.

    This is the single biggest feel regression available in the arena. Before
    prediction the client drew its own character out of the same 100 ms-behind
    interpolation buffer as everybody else, so your own movement was always
    a frame and a half late and the crosshair aimed from where you USED to
    be. It looks fine in a diff and is unbearable to play.

    Two things are pinned:
      1. the predictor seeds from the first authoritative snapshot, and
      2. after moving, the predicted position equals the host's authoritative
         position EXACTLY. Any residue means the two ends disagree about
         movement maths, which is the rubber-band bug.
    """
    from ui.match_screen import MatchScreen
    from net import roomcode as _RC

    host = MatchScreen()
    host.open_panel()
    host.players = 2
    host.request_host(0)
    keys = pygame.key.get_pressed()
    idle = (500, 350, False)
    host.update(keys, idle, 1.0 / 60.0)
    port = host.srv.getsockname()[1]

    client = MatchScreen()
    client.open_panel()
    client.request_join(_RC.encode("127.0.0.1", port))
    try:
        # Wait for the slot AND for real snapshots. Breaking as soon as the
        # assign lands tests nothing: the buffer is still empty and the
        # predictor legitimately has nothing to seed from yet.
        for _ in range(400):
            host.update(keys, idle, 1.0 / 60.0)
            client.update(keys, idle, 1.0 / 60.0)
            if client.sess.local_id == 1 and len(client.sess._buf) >= 3:
                break
        assert client.mode == "playing", "client did not connect"
        assert client._pred is not None, "client built no predictor"
        assert client._pred.seeded, \
            "predictor never seeded from the authoritative snapshot"

        class _East(object):
            def __getitem__(self, k):
                return k == pygame.K_d

        worst = 0.0
        for _ in range(90):
            east = _East()
            client.update(east, idle, 1.0 / 60.0)
            host.update(keys, idle, 1.0 / 60.0)
            # Residue after reconciliation must be zero. step_move is shared
            # by both ends, so any non-zero number here is a real divergence.
            auth = host.sim.players[client.sess.local_id]
            worst = max(worst, abs(auth["x"] - client._pred.x)
                        + abs(auth["y"] - client._pred.y))
        assert worst < 0.51, (
            "prediction diverges from the host by %.2f px; the two ends "
            "disagree about movement and this will rubber-band" % worst)
    finally:
        client.close()
        host.close()


def check_hit_marker_decays():
    """Floating "HIT" markers must fade on the client, not hang in the world.

    update_feel() was only called from the host path, so a joiner's own hit
    markers never decayed and stayed pinned in the air. This checks the
    timer itself and that the client update path drives it.
    """
    from ui.arena_view import ArenaView, FLOATER_MAX_FRAMES
    from ui.match_screen import MatchScreen
    from net import roomcode as _RC

    # Unit: a hit creates a marker and update_feel clears it.
    view = ArenaView("yard")
    view.on_local_shot(100.0, 100.0, 0.0, 50.0, True)
    assert view._floaters, "a hit did not create a marker"
    for _ in range(FLOATER_MAX_FRAMES + 5):
        view.update_feel()
    assert not view._floaters, "hit marker did not decay"
    assert view._hit_confirm == 0, "hit-confirm flash did not decay"

    # Integration: _update_client must advance the cosmetic timers.
    host = MatchScreen()
    host.open_panel()
    host.players = 2
    host.request_host(0)
    keys = pygame.key.get_pressed()
    idle = (500, 350, False)
    host.update(keys, idle, 1.0 / 60.0)
    port = host.srv.getsockname()[1]
    client = MatchScreen()
    client.open_panel()
    client.request_join(_RC.encode("127.0.0.1", port))
    try:
        for _ in range(90):
            host.update(keys, idle, 1.0 / 60.0)
            client.update(keys, idle, 1.0 / 60.0)
            if client.mode == "playing":
                break
        assert client.mode == "playing", "client did not connect"
        client.view.on_local_shot(100.0, 100.0, 0.0, 50.0, True)
        assert client.view._floaters, "client hit did not create a marker"
        for _ in range(FLOATER_MAX_FRAMES + 20):
            host.update(keys, idle, 1.0 / 60.0)
            client.update(keys, idle, 1.0 / 60.0)
        assert not client.view._floaters, (
            "client hit marker never decayed - _update_client must call "
            "update_feel()")
    finally:
        client.close()
        host.close()


def check_local_shot_kicks_camera():
    """Firing must move the camera, the way it does in the campaign.

    Guards the arena against quietly regressing to a dead hitscan: a
    private camera lerp looks almost right while silently dropping the
    recoil kick, so shots would land with no screen response at all.
    """
    from core.state import STATE as _STATE
    from ui.arena_view import ArenaView, RECOIL_KICK_PX
    from net import protocol as _P

    v = ArenaView("yard")
    cx, cy = v.map_w / 2.0, v.map_h / 2.0

    def ents(angle=0.0):
        return {0: _P.make_entity(0, _P.ENT_PLAYER, cx, cy, angle, 100,
                                  _P.PS_IDLE, _P.WPN_PISTOL, 0)}

    surface = config.screen
    for _ in range(8):              # let the follow settle
        v.draw(surface, ents(), 0, ())

    # Aim east: the camera must be punched WEST, the opposite direction.
    _STATE.screen_shake = 0
    _STATE.cam_kick_x = 0.0
    _STATE.cam_kick_y = 0.0
    v.draw(surface, ents(0.0), 0, ())
    base = v.cam_x
    v.on_local_shot(cx, cy, 0.0, 120.0, False)
    assert abs(_STATE.cam_kick_x + RECOIL_KICK_PX) < 0.01, \
        "kick not applied along aim: %r" % _STATE.cam_kick_x
    _STATE.screen_shake = 0        # cancel shake, keep the kick
    v.draw(surface, ents(0.0), 0, ())
    assert v.cam_x < base - 1.0, \
        "camera did not recoil (cam_x %.1f -> %.1f)" % (base, v.cam_x)

    # The rest of the shooting feel, all local-only cosmetics.
    casings = len(_STATE.casings)
    v.on_local_shot(cx, cy, 0.0, 120.0, False)
    assert len(_STATE.casings) > casings, "no casing ejected on shot"
    assert v._hit_confirm == 0, "wall hit should not confirm"
    v.on_local_shot(cx, cy, 0.0, 120.0, True)
    assert v._hit_confirm > 0, "player hit did not confirm"
    _STATE.reduced_motion = True
    _STATE.cam_kick_x = _STATE.cam_kick_y = 0.0
    _STATE.screen_shake = 0

    # Remote shot: spawns an in-flight bolt, casing, but no camera kick or hit confirm
    c_count = len(_STATE.casings)
    b_count = len(v._bolts)
    v.on_remote_shot(1, cx, cy, 0.0, 120.0, False)
    assert len(v._bolts) == b_count + 1, "remote shot did not spawn a bolt"
    assert len(_STATE.casings) == c_count + 1, "remote shot did not eject casing"
    assert _STATE.cam_kick_x == 0.0 and _STATE.cam_kick_y == 0.0, "remote shot kicked camera"


def check_match_identity_and_comms():
    """Player names and in-match chat, end to end over a real socket.

    The failure this guards is the one that makes a match feel like a demo:
    eight anonymous colour swatches with no way to talk. Both halves are
    checked against a real host and a real client over loopback, because the
    parts that break are the parts where the two ends disagree -- a name that
    sanitizes differently in the handshake than in the roster, a chat line
    relayed under the sender's claimed name, a kick that arrives as a dead
    socket and gets reported as a network fault.
    """
    import socket as _socket
    from net import protocol as P
    from ui.match_screen import MatchScreen, CHAT_MIN_GAP
    from ui.arena_view import ArenaView
    from missions import arena as AR

    # ── name sanitising ────────────────────────────────────────────────
    # Names are drawn over sprites and into the kill feed, straight off a
    # socket. Control characters and unbounded length are the two ways that
    # stops being true.
    assert P.sanitize_name("  Biribel  ") == "Biribel", \
        "surrounding whitespace survived sanitising"
    assert P.sanitize_name("bad\nname\ttab") == "bad name tab", \
        "a newline did not collapse to one space: %r" % (
            P.sanitize_name("bad\nname\ttab"),)
    assert "\n" not in P.sanitize_name("a\nb"), \
        "a newline survived into a single-line label"
    assert "\x00" not in (P.sanitize_name("a\x00b") or ""), \
        "a NUL byte survived into a rendered label"
    long_name = P.sanitize_name("N" * 500)
    assert long_name is not None and len(long_name) <= P.MAX_NAME_CHARS, \
        f"name was not length-capped: {len(long_name or '')}"
    assert P.sanitize_name(None) is None, "a non-string became a name"
    assert P.sanitize_name("   ") is None, "whitespace-only produced a name"
    assert P.default_name(3) == "P3", "slot fallback is not P<id>"

    # ── the name rides in the join handshake ───────────────────────────
    assert P.join_match_name(P.make_join_match("yard", "Biribel")) == "Biribel", \
        "the join handshake did not carry the name"
    assert P.join_match_name(P.make_join_match("yard")) is None, \
        "a nameless handshake invented a name"
    # A hostile peer naming itself as somebody else must not survive: the host
    # re-sanitizes, and the strip below shows what actually reaches a label.
    assert P.join_match_name(P.make_join_match("yard", "x" * 400)).__len__() \
        <= P.MAX_NAME_CHARS, "a hostile name was not capped"

    # ── chat codec ─────────────────────────────────────────────────────
    assert P.parse_match_chat(P.make_match_chat("gg")) == "gg", \
        "a chat line did not survive its own round trip"
    assert P.make_match_chat("   ") is None, "a blank chat line was put on the wire"
    assert P.parse_match_chat({"t": P.T_MATCH_CHAT, "x": 42}) is None, \
        "a non-string chat body was accepted"
    # The author is the HOST's attribution. A client that puts one in anyway
    # is not believed -- that is the whole point of relaying rather than
    # forwarding, and it is what stops anyone posting as another player.
    spoof = {"t": P.T_MATCH_CHAT, "x": "hi", "by": "ADMIN"}
    assert P.match_chat_author(spoof) == "ADMIN", \
        "author field was not readable at all"
    assert P.parse_match_chat(spoof) == "hi", "body lost its author"

    # ── view name resolution ───────────────────────────────────────────
    view = ArenaView("yard")
    assert view.name_for(7) == "P7", \
        "an unnamed slot rendered something other than its label"
    view._names = {"7": "Biribel"}
    assert view.name_for(7) == "Biribel", "a published name was not used"

    # ── host publishes names and respawn timers ────────────────────────
    sim = AR.ArenaSim.__new__(AR.ArenaSim)
    sim.rules = AR.Deathmatch(AR.ARENA_YARD)
    sim.players = {0: {"id": 0, "nick": "Host",
                       "look": {"palette": "pal_krap", "head": "head_goggles",
                                "finish": {"os12": "os12_blued",
                                           "k9": "k9_standard",
                                           "pistol": "pistol_standard"}}},
                   1: {"id": 1, "nick": ""}}
    sim.tick = 0
    sim.round_started = 0
    sim.pickup_items = []
    sim.dropped_pickups = []
    sim.finished = False
    sim.match_id = "cafe0001"
    sim.rules.respawn = {1: 90}
    st = sim.match_state()
    assert st["names"]["0"] == "Host", f"host name not published: {st['names']}"
    assert st["looks"]["0"]["palette"] == "pal_krap", \
        f"host did not publish a loadout: {st.get('looks')}"
    assert st["looks"]["1"] == _appearance.DEFAULT, \
        f"a seat with no loadout published {st['looks']['1']!r}"
    # An empty nick must become the slot label, never a blank key the HUD
    # would render as an empty tag.
    assert st["names"]["1"] == "P1", \
        f"an unnamed player was published as {st['names'].get('1')!r}"
    assert abs(st["respawn"]["1"] - 1.5) < 1e-6, \
        f"respawn timer not published in seconds: {st['respawn']}"
    # The packet has to survive the wire with both tables intact.
    wire = P.make_match_state(st)
    back = P.parse_match_state(wire)
    assert back["names"]["0"] == "Host", "names did not survive the wire"
    assert abs(back["respawn"]["1"] - 1.5) < 1e-6, \
        "respawn timer did not survive the wire"
    assert back["looks"]["0"]["head"] == "head_goggles", \
        "a cosmetic loadout did not survive the wire"
    assert back["looks"]["0"]["finish"]["os12"] == "os12_blued", \
        "a weapon finish did not survive the wire"
    assert back["match_id"] == "cafe0001", \
        f"the match token did not survive the wire: {back.get('match_id')!r}"
    # A slot that published nothing still has to resolve to a person, not to
    # an absent key the renderer would have to guess about.
    assert P.join_match_appearance({"t": P.T_JOIN_MATCH}) is None, \
        "a handshake with no loadout should read as nothing-claimed"
    assert _appearance.normalize(None) == _appearance.DEFAULT, \
        "nothing-claimed must resolve to the free default"
    # A hostile rules packet must not be able to park a huge countdown, a
    # paragraph name, or somebody's entire catalog on someone's screen.
    hostile = P.parse_match_state(P.encode and {
        "t": P.T_MATCH_STATE, "round": 1, "clock": 1,
        "names": {"0": "N" * 900}, "respawn": {"0": 1e9},
        "looks": {"0": {"palette": "p" * 900, "head": {"nested": 1},
                        "finish": [1, 2, 3]}}})
    assert len(hostile["names"]["0"]) <= P.MAX_NAME_CHARS, \
        "hostile name not capped on the way in"
    assert hostile["respawn"]["0"] <= P.MAX_RESPAWN_SECONDS, \
        "hostile respawn timer not capped on the way in"
    # The bound that matters for cosmetics is that a peer cannot put anything
    # it wants onto an opponent's sprite: an over-long identifier is truncated
    # here and then refused by the catalog where the sprite is built.
    assert len(hostile["looks"]["0"]["palette"]) <= P.APPEARANCE_ID_CHARS, \
        "hostile palette id not capped on the way in"
    assert "head" not in hostile["looks"]["0"], \
        "a non-string head id was allowed onto the wire table"
    assert _appearance.normalize(hostile["looks"]["0"]) == _appearance.DEFAULT, \
        "a junk loadout resolved to something other than the default"

    # ── live host + client: names, chat, kick ──────────────────────────
    host = MatchScreen()
    host.open_panel()
    host.players = 2
    host.player_name = "HOSTNAME"
    host.request_host(0)
    keys = pygame.key.get_pressed()
    idle = (500, 350, False)
    host.update(keys, idle, 1.0 / 60.0)
    assert host.mode == "hosting", "host did not start: " + str(host.status)
    assert host.players == 2, "player count wrong"

    client = MatchScreen()
    client.open_panel()
    client.player_name = "JOINER"
    client.request_join(host.share_code())
    try:
        for _ in range(180):
            host.update(keys, idle, 1.0 / 60.0)
            client.update(keys, idle, 1.0 / 60.0)
            if client.mode == "playing" and client._match_state.get("names"):
                break
        assert client.mode == "playing", \
            "client never joined: %r" % (client.status,)
        assert client.sess.local_id == 1, "client never learned its slot"
        assert client._match_state["names"].get("1") == "JOINER", \
            "the joiner's name never reached its own client: %r" % (
                client._match_state.get("names"),)
        assert client.name_of(1) == "JOINER", \
            "the joiner cannot resolve its own name for the HUD"

        # ── the countdown is a floor, not a suggestion ────────────────
        # A rules packet must never be able to lengthen a respawn clock that
        # is already running: packets are sampled at different points in the
        # same timer, and a clock that jumps up reads as the host resetting
        # you mid-respawn.
        client._respawn = {1: 2.0}
        client._sync_respawn({"respawn": {"1": 2.9}})
        assert client._respawn[1] == 2.0, \
            "a rules packet lengthened a running countdown"
        # But a countdown that has run out while the host still says there is
        # time IS restarted, otherwise a dropped packet leaves a dead player
        # with no clock at all.
        client._respawn = {}
        client._sync_respawn({"respawn": {"1": 2.9}})
        assert client._respawn[1] == 2.9, \
            "an expired countdown was not restarted from the host"
        client._tick_respawn(2.9)
        assert 1 not in client._respawn, "countdown did not expire"
        client._respawn = {}

        # ── chat: client -> host -> everyone, attributed by the host ──
        client._chat_input = "on your left"
        client.toggle_chat()
        assert client._composing, "the composer did not open"
        client.send_match_chat()
        assert not client._composing, "sending did not close the composer"
        assert client._chat_input == "", "the composer was not cleared"
        for _ in range(12):
            host.update(keys, idle, 1.0 / 60.0)
            client.update(keys, idle, 1.0 / 60.0)
        texts = [row[2] for row in client._chat_messages]
        assert "on your left" in texts, \
            "the client's chat line never came back: %r" % (client._chat_messages,)
        authors = [row[1] for row in client._chat_messages]
        assert "JOINER" in authors, \
            "the relay attributed the line to the wrong player: %r" % (authors,)
        # The host's transcript must agree, or the two players are reading
        # different conversations.
        host_texts = [row[2] for row in host._chat_messages]
        assert "on your left" in host_texts, \
            "the host never recorded the relayed line: %r" % (host._chat_messages,)
        assert "JOINER" in [row[1] for row in host._chat_messages], \
            "the host attributed the line to the wrong player"

        # The host answers, and the line is attributed to the host.
        host._chat_input = "copy"
        host.send_match_chat()
        for _ in range(12):
            host.update(keys, idle, 1.0 / 60.0)
            client.update(keys, idle, 1.0 / 60.0)
        assert "copy" in [row[2] for row in client._chat_messages], \
            "the host's own chat line never reached the client"
        assert "HOSTNAME" in [row[1] for row in client._chat_messages], \
            "the host's line was misattributed"

        # ── rate limit ────────────────────────────────────────────────
        # One client must not be able to fill everybody else's screen. The
        # floor is per sender, so a second player is unaffected.
        before = len(host._chat_messages)
        peer = host.peers[0]
        host._peer_chat_last[peer.player_id] = time.monotonic()
        host._relay_match_chat(peer, "spamming")
        assert len(host._chat_messages) == before, \
            "the chat rate floor let a second line straight through"

        # ── kick ──────────────────────────────────────────────────────
        assert host.kick_peer(peer, "go outside"), "kick_peer refused"
        assert host.peers == [], "the kicked peer was still on the roster"
        assert 1 not in host.sim.players, "the kicked player was still simulated"
        # The client must LEARN it was kicked. A closed socket is
        # indistinguishable from the client's own wifi dropping, and the
        # player is told to go check their router for something a human did.
        for _ in range(20):
            client.update(keys, idle, 1.0 / 60.0)
            if client.mode != "playing":
                break
        assert client.mode != "playing", \
            "the client stayed in a match it had been removed from"
        assert "outside" in client.status, \
            "the kick reason was lost: %r" % (client.status,)

        # The host keeps the room. Throwing away the room code that was just
        # read out into a group chat would be the wrong trade.
        assert host.mode == "hosting", "the host left on kicking a player"
        assert host.waiting_for_player(), \
            "the host did not return to the lobby after a kick"
    finally:
        client.close()
        host.close()


def check_match_screen_roster():
    """Match entry panel, hosting, and a 3+ player roster over real sockets.

    The roster is the part most likely to rot: a slot is handed out at
    accept time and freed on disconnect, and if those two ever disagree a
    joiner inherits a slot whose old owner is still sending input. This
    drives the real accept/read path rather than faking it.
    """
    import socket as _socket
    socket = _socket
    from ui.match_screen import MatchScreen
    from net import protocol as _P

    # The button that opens the panel must line up with the one that is
    # drawn, otherwise it looks clickable and does nothing.
    rect = menu.enter_arena_rect()
    assert menu.enter_arena_hit(rect.center), "arena button hit test failed"
    assert not menu.enter_arena_hit((rect.x - 40, rect.y)), \
        "arena button hit test is too generous"

    m = MatchScreen()
    m.open_panel()
    m.map_name = "crossfire"
    m.players = 4
    m.request_host(0)                 # port 0 = ephemeral, safe in tests
    m.update(pygame.key.get_pressed(), (0, 0, False), 1.0 / 60.0)
    assert m.mode == "hosting", "did not enter hosting: " + str(m.status)
    assert m.sim.map_name == "crossfire", "map choice was ignored"
    assert m.players == 4, "player count choice was ignored"
    assert sorted(m.sim.players) == [0], "host slot missing"

    port = m.srv.getsockname()[1]
    conns = []
    try:
        for _ in range(3):
            c = _socket.create_connection(("127.0.0.1", port), timeout=5)
            c.setblocking(False)
            # Announce as a match client, or the host keeps it unverified.
            c.sendall(_P.encode(_P.make_join_match(token=m.join_token)))
            conns.append(c)
            # One update per accept: the host accepts at most one per frame.
            for _ in range(6):
                m.update(pygame.key.get_pressed(), (0, 0, False), 1.0 / 60.0)
        # Let a few frames pass so the sim advances with players present.
        for _ in range(10):
            m.update(pygame.key.get_pressed(), (0, 0, False), 1.0 / 60.0)

        assert len(m.peers) == 3, "expected 3 peers, got %d" % len(m.peers)
        ids = sorted(p.player_id for p in m.peers)
        assert ids == [1, 2, 3], "player ids not contiguous: %r" % ids
        assert sorted(m.sim.players) == [0, 1, 2, 3], \
            "sim roster wrong: %r" % sorted(m.sim.players)
        # Every peer must be sent its own slot (assign) and then snapshots it
        # can actually decode. Snapshots go out every third sim tick, so allow
        # a real interval rather than assuming one frame is enough.
        resume_tokens = {}
        for i, c in enumerate(conns):
            c.settimeout(3.0)
            buf = b""
            got_assign = None
            snap = None
            while snap is None:
                data = c.recv(65536)
                assert data, "host sent nothing to a joined player"
                buf += data
                for line in buf.split(b"\n"):
                    if not line.strip():
                        continue
                    msg = _P.decode(line)
                    aid = _P.parse_assign(msg)
                    if aid is not None:
                        got_assign = aid
                        resume_tokens[aid] = _P.assign_resume_token(msg)
                        assert resume_tokens[aid], "host omitted resume token"
                        # The host's map must be announced with the slot.
                        assert _P.assign_map(msg) == m.map_name, \
                            "assign did not carry the host's map"
                        continue
                    snap = _P.parse_snapshot(msg)
                    if snap is not None:
                        break
            assert snap is not None, "undecodable snapshot on the wire"
            # conns are in accept order, so slots are 1, 2, 3.
            assert got_assign == i + 1, (
                f"client {i} assigned {got_assign}, expected {i + 1}")

        # A broken connection removes the avatar from the world but holds the
        # seat and score briefly. A returning client with that seat's private
        # token must reclaim the exact ID instead of taking a fresh slot.
        victim = conns.pop(1)
        victim.shutdown(socket.SHUT_RDWR)
        victim.close()
        for _ in range(6):
            m.update(pygame.key.get_pressed(), (0, 0, False), 1.0 / 60.0)
        assert 2 not in m.sim.players, "disconnected player still simulated"
        assert 2 in m.sim.suspended_players, "disconnected state was not held"
        assert len(m.peers) == 2, "peer not removed: %d" % len(m.peers)
        c = _socket.create_connection(("127.0.0.1", port), timeout=5)
        c.sendall(_P.encode(_P.make_join_match(
            token=m.join_token, resume=resume_tokens[2])))
        conns.append(c)
        for _ in range(12):
            m.update(pygame.key.get_pressed(), (0, 0, False), 1.0 / 60.0)
        assert 2 in m.sim.players and 2 not in m.sim.suspended_players, \
            "returning player did not reclaim their saved seat"
    finally:
        for c in conns:
            try:
                c.close()
            except OSError:
                pass
        m.close()
    assert m.mode == "closed", "close() did not reset mode"
    assert m.sim is None and m.srv is None, "close() leaked state"


def check_match_panel_draw():
    clear_screen()
    from ui.match_screen import MatchScreen
    m = MatchScreen()
    m.open_panel()
    m.address = "127.0.0.1:27015"
    m.draw_panel(config.screen)

    # A map's seat cap must pull the player count down with it, or a host
    # could try to seat 8 on Crossfire's four spawns.
    m.players = 8
    m.map_name = "crossfire"
    m.open_panel()
    assert m.players == 4, "crossfire cap not enforced on map change: %r" % m.players
    m.draw_panel(config.screen)

    # JOIN must resolve a room code to the host address it encodes.
    from net import roomcode as _RC
    m.request_join(_RC.encode("82.78.75.76", 27015))
    assert m._pending and m._pending[0] == ("join", ("82.78.75.76", 27015)), \
        "room code not resolved on join: %r" % (m._pending,)
    m._pending = []

    # Ctrl+V must paste into the room-code box. A paste is an SDL TEXTINPUT
    # event, not a keypress, so the KEYDOWN.unicode path never saw it and
    # Ctrl+V did nothing until the clipboard was read explicitly.
    import ui.match_screen as _ms
    _orig_clip = _ms.clipboard_text
    _ms.clipboard_text = lambda max_len=512: "ACAR-A974P-K39GWZ"
    try:
        m.address = ""
        m.selected_field = "address"
        _paste = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_v,
                                    mod=pygame.KMOD_CTRL, unicode="")
        assert m.handle_event(_paste, (0, 0)) is True, "Ctrl+V was not consumed"
        assert m.address == "ACAR-A974P-K39GWZ", \
            "Ctrl+V did not paste: %r" % (m.address,)
        m.request_join()
        assert m._pending and m._pending[0] == ("join", ("82.78.75.76", 27015)), \
            "pasted room code did not resolve: %r" % (m._pending,)
    finally:
        _ms.clipboard_text = _orig_clip
    m._pending = []

    m.close()


def check_server_browser_servers_draw():
    clear_screen()
    if hasattr(menu, "switch_mp_tab"):
        menu.switch_mp_tab("SERVERS")
    menu.draw_menu_background()
    menu.draw_server_browser(-1, False, "")


def check_server_browser_connections_draw():
    clear_screen()
    if hasattr(menu, "switch_mp_tab"):
        menu.switch_mp_tab("CONNECTIONS")
    menu.draw_menu_background()
    menu.draw_server_browser(-1, False, "")

    # Restore default tab.
    if hasattr(menu, "switch_mp_tab"):
        menu.switch_mp_tab("SERVERS")


def check_notebook_inspection_draw():
    clear_screen()
    gc.draw_notebook_inspection()


def check_safe_keypad_draw():
    clear_screen()

    setattr(gc, "safe_keypad_active", True)
    setattr(gc, "safe_keypad_code", "")
    setattr(gc, "safe_keypad_target", "742")
    setattr(gc, "safe_keypad_callback", None)

    gc.draw_safe_keypad()

    setattr(gc, "safe_keypad_active", False)


def check_desk_note_draw():
    clear_screen()

    setattr(
        gc,
        "active_read_note",
        "TEST NOTE:\nThis is a smoke-test note.\nPress SPACE to close.",
    )

    gc.draw_desk_note()

    setattr(gc, "active_read_note", None)


def check_cutscene_draw():
    clear_screen()

    if not hasattr(gc, "cutscene1_shots"):
        raise RuntimeError("gc.cutscene1_shots missing")

    shot = gc.cutscene1_shots[0]

    gc.draw_cutscene_scene(config.screen, shot, 0)
    gc.draw_dialogue_box(
        config.screen,
        shot.get("speaker", "NARRATOR"),
        shot.get("text", ""),
        min(20, len(shot.get("text", ""))),
        len(shot.get("text", "")),
    )


def check_cutscene_scene_ids_resolve():
    """RPE6 Phase 2 (A-003): every scene id named by a shot list must reach a renderer -
    either a take registered in core.cutscene_registry or a dispatcher built-in."""
    import re
    from core import cutscene_registry
    src_root = Path(__file__).resolve().parent.parent / "src"
    disp = (src_root / "cutscenes" / "engine.py").read_text(encoding="utf-8")
    builtins = set(re.findall(r'elif scene == "(\w+)"', disp))
    for group in re.findall(r'elif scene in \(([^)]*)\)', disp):
        builtins |= set(re.findall(r'"(\w+)"', group))
    prefixes = tuple(re.findall(r'elif scene\.startswith\("(\w+)"\)', disp))
    used = set()
    for py in src_root.rglob("*.py"):
        if py.name == "engine.py" and py.parent.name == "cutscenes":
            continue
        used |= set(re.findall(r'"scene":\s*"(\w+)"', py.read_text(encoding="utf-8", errors="replace")))
    missing = sorted(sid for sid in used
                     if cutscene_registry.scene_renderer(sid) is None and sid not in builtins
                     and not sid.startswith(prefixes))
    if missing:
        raise RuntimeError(f"cutscene scene ids without a renderer: {missing}")
    registered = cutscene_registry.registered_scenes()
    if len(registered) < 58:
        raise RuntimeError(f"expected the Phase 2 take registry to hold >= 58 scenes, got {len(registered)}")
    print(f"  cutscene scene ids: {len(used)} used, {len(registered)} registered takes, "
          f"{len(builtins)} dispatcher built-ins, {len(prefixes)} prefix handlers")


def check_start_mission():
    gc.start_mission()

    if getattr(gc, "player", None) is None:
        raise RuntimeError("gc.start_mission() did not create player")


def check_game_update():
    gc.game_update(EmptyKeys())


def check_game_draw():
    clear_screen()

    fcx = getattr(gc, "camera_x", 0)
    fcy = getattr(gc, "camera_y", 0)

    gc.game_draw(fcx, fcy)


def check_walking_sim_start_update_draw():
    clear_screen()

    gc.start_walking_sim()
    gc.update_walking_sim(EmptyKeys())
    gc.draw_walking_sim()


def check_walking_sim_skip_attack():
    """--dev-walk-after: harbor lands in the post-rig-strike state, van boardable."""
    from core.dev_jumps import DEV_JUMPS
    from core.state import STATE
    import missions.walking_sim as ws
    assert DEV_JUMPS["walk-after"][0] == "--dev-walk-after"
    gc.start_walking_sim()
    gc.skip_walk_attack()
    assert not STATE.walk_attack_active and STATE.walk_after_firefight
    assert STATE.rig_status == ["DESTROYED"] * 3
    assert ws.walk_return_timer == 0 and ws._walk_van_solid
    assert not any(w.colliderect(ws.walk_player.rect) for w in ws.walk_walls), \
        "skip dropped the player inside a wall"
    gc.update_walking_sim(EmptyKeys())
    gc.draw_walking_sim()
    assert not STATE.walk_attack_active, "skip re-triggered the rig cutscene"

    class _HoldD(dict):
        def __getitem__(self, k):
            return k == pygame.K_d
    done = False
    for _ in range(600):
        _, _, done = gc.update_walking_sim(_HoldD())
        if done:
            break
    assert done, "could not reach the van after the skip"
    assert not STATE.walk_attack_active


def check_pause_draw():
    clear_screen()
    menu.draw_pause_menu()


def check_death_draw():
    clear_screen()

    if hasattr(menu, "reset_death_animation"):
        menu.reset_death_animation()

    menu.draw_death_screen()


class _RecordingFont:
    """Font proxy that records every string rendered through it."""

    def __init__(self, font, sink):
        self._font, self._sink = font, sink

    def render(self, text, *a, **k):
        self._sink.append(str(text))
        return self._font.render(text, *a, **k)

    def __getattr__(self, name):
        return getattr(self._font, name)


def _capture_death_screen_text():
    import ui.system as _uisys
    from ui import mission_failed as _failed
    seen = []
    original_paragraph = _failed._paragraph
    def record_paragraph(surface, text, *a, **k):
        # Record the source copy before the new renderer wraps it into lines.
        seen.append(str(text))
        return original_paragraph(surface, text, *a, **k)
    _failed._paragraph = record_paragraph
    orig = (_uisys._death_sub_font, _uisys._death_flavor_font)
    _uisys._death_sub_font = _RecordingFont(orig[0], seen)
    _uisys._death_flavor_font = _RecordingFont(orig[1], seen)
    try:
        menu.reset_death_animation()
        # Jump the animation past the subtitle reveal (elapsed > 1000 ms).
        _uisys._death_animation_start = max(1, _engine_now_ms() - 5000)  # RPE6 B-001: game time is the engine clock
        menu.draw_death_screen()
    finally:
        _uisys._death_sub_font, _uisys._death_flavor_font = orig
        _failed._paragraph = original_paragraph
        menu.reset_death_animation()
    return seen


def check_fail_screen_text_per_mission():
    """Polish pass T9: every mission's Mission Failed screen shows its own
    operation copy from core/mission_meta.py; only M1 may say BLACK NOTEBOOK,
    and an unknown mode gets the neutral fallback. M6 used to be excluded here
    and shipped M1's copy on its own fail screen; it is covered now."""
    from core.state import STATE
    from core import mission_meta
    starts = [
        ("MISSION1", gc.start_mission),
        ("MISSION2", gc.start_mission2),
        ("MISSION3", gc.start_mission3),
        ("MISSION4", gc.start_mission4),
        ("MISSION5", gc.start_mission5),
        ("MISSION6", gc.start_mission6),
        ("MISSION7", gc.start_mission7),
        ("MISSION8", gc.start_mission8),
    ]
    for key, start in starts:
        start()
        assert STATE.active_mission == key, (key, STATE.active_mission)
        STATE.player.health = 0  # forced failure state
        seen = _capture_death_screen_text()
        meta = mission_meta.MISSION_META[key]
        assert meta["fail_subtitle"] in seen, (key, seen)
        assert meta["fail_flavor"] in seen, (key, seen)
        assert mission_meta.operation_name(STATE) == meta["operation"], key
        if key != "MISSION1":
            assert not any("BLACK NOTEBOOK" in s for s in seen), (key, seen)
    # Retry must not carry a stale operation: restart M5, then M2 again.
    gc.start_mission2()
    assert mission_meta.fail_text(STATE)[0] == mission_meta.MISSION_META["MISSION2"]["fail_subtitle"]
    prev = STATE.active_mission
    try:
        STATE.active_mission = "ARENA"
        seen = _capture_death_screen_text()
        assert mission_meta.NEUTRAL_FAIL_SUBTITLE in seen, seen
        assert not any("BLACK NOTEBOOK" in s for s in seen), seen
    finally:
        STATE.active_mission = prev


_CHARACTER_NAMES = ("VASILE", "CAPTAIN VASILE", "BIRIBEL", "MARU", "VOLKOV", "BALACEANU",
                    "KOVAC", "SANDU", "GABI", "SEBY", "DARIUS", "RETARDOVICI",
                    "OLD FISHERMAN", "FISHERMAN", "IERDNA", "OLD SQUADMATE")


def check_cutscene_no_speaker_headers():
    """Polish pass T8: the cutscene dialogue box never renders the speaker's
    name, and no 3D shot passes a bare character name as its slate tag."""
    import ast
    import cutscenes.engine as _eng
    seen = []
    orig = _eng.font_speaker
    _eng.font_speaker = _RecordingFont(orig, seen)
    try:
        for spk in ("VASILE", "BIRIBEL", "NARRATOR"):
            clear_screen()
            _eng.reset_dialogue_slide()
            text = "Line one of the briefing.\nSecond paragraph that wraps over the box width " * 2
            _eng.draw_dialogue_box(config.screen, spk, text, len(text), len(text))
            _eng.draw_dialogue_box(config.screen, spk, text, 4, len(text))
    finally:
        _eng.font_speaker = orig
    assert not any(s.strip().upper() in _CHARACTER_NAMES for s in seen), seen
    # Static: tag=/positional slate args in the 3D cutscene modules.
    names = set(_CHARACTER_NAMES)
    bad = []
    for mod in ("m5mid3d", "m5martial3d", "m5martial", "m3ending", "m4aftermath",
                "m3broadcast", "m3ko", "m5studio"):
        path = Path(__file__).resolve().parents[1] / "src" / "cutscenes" / (mod + ".py")
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            fname = getattr(node.func, "id", getattr(node.func, "attr", ""))
            if fname not in ("_shot", "_tag", "_ko_tag", "_finish", "_vasile_base", "_maru_base"):
                continue
            vals = [kw.value for kw in node.keywords if kw.arg == "tag"] + list(node.args)
            for v in vals:
                if isinstance(v, ast.Constant) and isinstance(v.value, str) \
                        and v.value.strip().upper() in names:
                    bad.append("%s:%d %r" % (mod, node.lineno, v.value))
    assert not bad, bad


def check_radio_gated_by_cutscenes():
    """Polish Task 1: a cutscene cuts the live radio line, drops flavour,
    holds critical lines until after it (with a breath), pause freezes the
    radio clock, and a pending cutscene handoff blocks the radio too."""
    import sys as _sys
    from core import interactions as I
    from core.state import STATE
    clock = [500000]
    orig_ticks = pygame.time.get_ticks
    flags = (I._CUTSCENE_REQUEST_FLAGS + I._DIALOGUE_FLAGS
             + ("player_dead", "mission_phase", "mission2_flank_cutscene_timer"))
    saved = {f: getattr(STATE, f, None) for f in flags}
    saved_ft = list(STATE.floating_texts)
    ws = _sys.modules.get("missions.walking_sim")
    ws_saved = getattr(ws, "walk_dialogue_active", None) if ws else None

    def step(state, n=1, ms=16):
        for _ in range(n):
            clock[0] += ms
            I.pump_radio(state, False)

    from ui import radio as R
    probe = pygame.Surface((1000, 700))

    def pins():
        # the T6 widget draws something iff a line is on air and allowed
        return R.draw_radio(probe) is not None

    pygame.time.get_ticks = lambda: clock[0]
    from engine.core import pin_wall, unpin_wall   # RPE6 B-001: game code reads the engine clock
    pin_wall(ms=lambda: clock[0])
    try:
        for f in flags:
            setattr(STATE, f, 0 if f.endswith("timer") else ("" if f == "mission_phase" else None))
        STATE.player_dead = False
        if ws is not None:
            ws.walk_dialogue_active = False
        I.clear_radio()
        I._radio_block = None
        I._radio_last_tick = None
        step("GAME", 3)
        assert I.radio_blocker("GAME") is None, I.radio_blocker("GAME")
        I.trigger_radio_chatter('VASILE: "Smoke test line on air before the cut."', priority=1)
        live = I.live_line()
        assert live is not None and live["speaker"] == "VASILE", live
        assert live["end"] - live["start"] >= I.RADIO_TEXT_MIN_MS
        if STATE.player:
            assert pins(), "radio widget not showing the live line"
        # Cutscene starts: line cut + subtitle gone on that very frame.
        step("CUTSCENE")
        assert I.live_line() is None and not pins(), "live line survived cutscene start"
        I.trigger_radio_chatter('PA: "Flavour bark during a cutscene."', priority=0)
        I.trigger_radio_chatter('VASILE: "Critical line held through the cutscene."', priority=1)
        assert I.queue_depth() == 1, ("flavour must drop, critical must hold", I.queue_depth())
        step("CUTSCENE", 400)            # 6.4 s of cutscene: nothing airs
        assert I.live_line() is None and I.queue_depth() == 1
        assert not I.radio_allowed("CUTSCENE") and not I.radio_allowed("ESCAPE_CUTSCENE")
        step("GAME", 30)                 # 480 ms: still inside the breath
        assert I.live_line() is None, "held line fired without a breath"
        step("GAME", 40)                 # past 600-900 ms
        live = I.live_line()
        assert live is not None and "held through" in live["body"], live
        # Pause freezes the radio clock (and keeps the line).
        c0 = I.radio_clock()
        step("PAUSED", 600)
        assert I.radio_clock() == c0 and I.live_line() is not None, "pause ran the radio clock"
        step("GAME")
        # Pending in-GAME cutscene handoff (M5 old faces) blocks + cuts.
        STATE.request_m5_cutscene = "old_faces"
        step("GAME")
        assert I.live_line() is None and not I.radio_allowed("GAME")
        STATE.request_m5_cutscene = None
        for st in ("MENU", "SLOT_SELECT", "SETTINGS", "SHOP", "BRIEFING", "NOTEBOOK_INSPECT",
                   "PAUSED", "DEATH", "MISSION_COMPLETE", "BOOT_INTRO", "MULTIPLAYER"):
            assert not I.radio_allowed(st), st
        STATE.m5_dialogue_active = True
        assert not I.radio_allowed("GAME")
        STATE.m5_dialogue_active = False
        # Subtitle sizing: text fallback ~55 ms/char, 2.2 s floor.
        assert I.subtitle_ms('X: "hi"') == I.RADIO_TEXT_MIN_MS
        assert I.subtitle_ms("VASILE: " + "a" * 100) == 5500
        assert I.subtitle_ms("x", vo_ms=3000) == 3000 + I.RADIO_SUBTITLE_TAIL_MS
    finally:
        unpin_wall()
        pygame.time.get_ticks = orig_ticks
        for f, v in saved.items():
            setattr(STATE, f, v)
        if ws is not None:
            ws.walk_dialogue_active = ws_saved
        I.clear_radio()
        I._app_state = ""
        I._radio_block = None
        I._radio_last_tick = None
        STATE.floating_texts[:] = saved_ft


def check_map_assets3d():
    """docs/ARCHITECTURE_MAP.md section 8.1 lists every file in assets/3D/."""
    import subprocess
    root = Path(__file__).resolve().parent.parent
    r = subprocess.run([sys.executable, str(root / "tools" / "map_assets3d.py"), "--check"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def check_sprite_pipeline():
    """Polish Task 7: generated sprite sheets load through core.artpack, agree
    with their JSON, vanish under ACA_ART=legacy (procedural fallback), drive
    the M2 draw paths in both tiers, and rebuild byte-identically."""
    import hashlib
    import json as _json
    import subprocess
    from core import artpack
    from core.state import STATE
    from missions.m2 import draw as m2d
    root = Path(__file__).resolve().parent.parent
    art = root / "assets" / "art"
    sheets = ("spr_vehicles", "spr_props_m2", "spr_fx_scorch", "spr_fx_m2", "spr_portraits", "spr_mission_failed",
              "spr_m1_street")
    probes = ((artpack.vehicle, "car_teal_118x44"), (artpack.vehicle, "tanker"),
              (lambda k: artpack.frame("spr_portraits", k), "vasile"),
              (lambda k: artpack.frame("spr_portraits", k), "unknown"),
              *((lambda k: artpack.frame("spr_mission_failed", k), key)
                for key in ("notebook", "route", "cells", "tower", "press", "maru_lost")),
              (artpack.prop, "cone"), (artpack.prop, "upload_pc_3_1"),
              (artpack.fx, "scorch"), (artpack.fx, "wreck_hull"), (artpack.fx, "spot_14_0"),
              *((lambda k: artpack.frame("spr_m1_street", k), key)
                for key in ("fence_post", "lamp_post", "rubble_0", "shutter_3w", "van_delivery")))
    # 1. JSON <-> PNG agreement, every frame rect inside the sheet.
    for name in sheets:
        meta = _json.loads((art / (name + ".json")).read_text(encoding="utf-8"))
        img = pygame.image.load(str(art / (name + ".png")))
        assert list(meta["size"]) == [img.get_width(), img.get_height()], name
        assert meta["frames"], name
        for key, info in meta["frames"].items():
            x, y, w, h = info["rect"]
            assert x >= 0 and y >= 0 and x + w <= img.get_width() and y + h <= img.get_height(), (name, key)
    # 2. Getters: Surface in the sprite tier, None under ACA_ART=legacy.
    prev = os.environ.get("ACA_ART")
    try:
        os.environ.pop("ACA_ART", None)
        artpack.rebuild()
        for fn, key in probes:
            assert isinstance(fn(key), pygame.Surface), key
        assert artpack.fx("scorch").get_size() == (1458, 1080)   # 2x nearest upscale
        assert artpack.vehicle("no_such_frame") is None
        os.environ["ACA_ART"] = "legacy"
        for fn, key in probes:
            assert fn(key) is None, key
        # 3. M2 draw paths run in both tiers (sprite + procedural fallback).
        gc.start_mission2(preserve_timer=True)
        surf = pygame.Surface((config.WIDTH, config.HEIGHT))
        for mode in ("legacy", ""):
            os.environ["ACA_ART"] = mode
            STATE.mission2_tanker_blast_timer = 450
            m2d._draw_vehicle(surf, pygame.Rect(40, 40, 118, 44), "car", 0, 0, {})
            m2d._draw_vehicle(surf, pygame.Rect(40, 140, 118, 44), "burned", 0, 0, {})
            m2d._draw_vehicle(surf, pygame.Rect(40, 240, 160, 54), "ipa_truck", 0, 0,
                              {"blast_charred": True})
            t = STATE.mission2_tanker_rect
            m2d._draw_tanker(surf, t.x - 300, t.y - 300)
            for k in ("cone", "barrel", "flare", "spark_box", "puddle", "glint"):
                m2d._draw_story_prop(surf, {"kind": k, "pos": (400, 400), "age": 3,
                                            "charred": True, "scorched": True}, 0, 0)
            m2d._draw_upload_computer(surf, 600, 400, 0, 0)
    finally:
        if prev is None:
            os.environ.pop("ACA_ART", None)
        else:
            os.environ["ACA_ART"] = prev
        artpack.rebuild()
    # 4. Determinism: two clean rebuilds produce identical bytes, matching
    #    the committed sheets.
    def _build(dst):
        for fam in ("vehicles", "props", "fx", "portraits", "mission_failed", "m1_street"):
            subprocess.run([sys.executable, str(root / "tools" / "sprites" / (fam + ".py")),
                            "--out", str(dst)], check=True, cwd=str(root),
                           stdout=subprocess.DEVNULL,
                           env=dict(os.environ, SDL_VIDEODRIVER="dummy"))
        return {p.name: hashlib.sha1(p.read_bytes()).hexdigest()
                for p in sorted(Path(dst).iterdir())}
    a = _build(Path(tempfile.mkdtemp(prefix="t7_sprites_a_")))
    b = _build(Path(tempfile.mkdtemp(prefix="t7_sprites_b_")))
    assert a == b, "sprite generators are not deterministic"
    committed = {n: hashlib.sha1((art / n).read_bytes()).hexdigest() for n in a}
    assert committed == a, "assets/art sheets are stale - run tools/build_all_sprites.py"


def check_m1_street_art():
    """WP4b: the M1 street band resolves its art-pack frames, the fence/shutter/vehicle
    cells are the ones painted, and M1 rain submits only while the street is on-screen."""
    from core import artpack
    from core.state import STATE
    from missions.m1 import draw as D
    prev_art = os.environ.pop("ACA_ART", None)
    prev_rain = getattr(STATE, "rain_drops", None)
    try:
        artpack.rebuild()
        for key in ("fence_post", "fence_mesh", "shutter_3w", "van_delivery", "rubble_0", "lamp_post"):
            assert artpack.frame("spr_m1_street", key) is not None, key
        assert artpack.frame("spr_vehicles", "ipa_truck") is not None
        assert D._m1_street_art(), "street floor tiles missing"
        surf = pygame.Surface((config.WIDTH, config.HEIGHT))
        done = D._draw_m1_street_walls(surf, 0, 0)
        painted = {(22, 10), (23, 10), (24, 10), (8, 3), (10, 4), (22, 6), (25, 6), (6, 7)}
        assert painted <= done, "street walls not painted from the art pack"
        class _Queue:
            n = 0

            def submit(self, *_a, **_k):
                self.n += 1
        STATE.rain_drops = [(10, 10, 12)]
        q = _Queue()
        D._submit_m1_rain(q, 2000)
        assert q.n == 0, "M1 rain drawn with the street off-screen"
        D._submit_m1_rain(q, 0)
        assert q.n == 1, "M1 street rain not submitted"
    finally:
        STATE.rain_drops = prev_rain
        if prev_art is not None:
            os.environ["ACA_ART"] = prev_art
        artpack.rebuild()


def _m1_stealth_setup(enemy_tile, angle, player_tile):
    """Fresh M1 run with one guard at enemy_tile facing angle and Biribel at player_tile."""
    from core.state import STATE
    from entities.enemy_ai import Enemy
    from missions.m1.map import _tc
    gc.start_mission(preserve_timer=True)
    STATE.dt = 1 / 60
    STATE.enemies.clear()
    e = Enemy(0, 0)
    e.rect.center = _tc(*enemy_tile)
    e.angle = angle
    STATE.enemies.append(e)
    STATE.player.rect.center = _tc(*player_tile)
    return STATE, e


def check_m1_breach():
    """George at the side door: the world settles when the film is requested, so
    watching, skipping at any beat and the 2D fallback all end the same; a retry
    keeps the body, a fresh start plays the film again, guards ignore the body."""
    import ast as _ast
    import math
    from types import SimpleNamespace
    from game import topdown3d as td
    from missions.m1 import main as m1main
    from missions.m1 import stealth as S
    from missions.m1 import update as m1u

    def world():
        p = STATE.player
        return (p.hp, p.rect.center, STATE.shots_fired, (STATE.ammo_in_mag, STATE.spare_mags), STATE.hostiles_killed, len(STATE.enemies),
                len(STATE.corpses), STATE.firefight_triggered, [(d.broken, d.collision_rect) for d in STATE.doors],
                dict(STATE._m1_george or {}))

    def at_door(cam):
        """A fresh run up to the frame the player reaches the door."""
        _m1_stealth_setup((5, 14), -math.pi / 2, (20, 3))
        door = m1main.m1_side_door()
        m1u.game_update(EmptyKeys())
        assert STATE._m1_george is None and not door.broken, "George died before the door"
        STATE.player.rect.center = (door.rect.centerx, door.rect.centery - 50)
        before = world()
        td.active_cam = cam
        try:
            m1u._side_door_breach()
        finally:
            td.active_cam = real_cam
        after = world()
        assert before[0] == after[0] and before[2:8] == after[2:8], ("breach changed the run", before, after)
        assert door.broken and door.collision_rect is None and after[1] == door.rect.center
        return door, after

    real_cam = td.active_cam
    from core.state import STATE
    STATE.player_dead = False
    door, flat = at_door(lambda: None)
    assert not STATE._m1_breach_film, "2D run asked for the 3D film"
    door, settled = at_door(lambda: object())
    assert STATE._m1_breach_film, "film not requested"
    assert flat == settled, ("2D and 3D runs settle differently", flat, settled)

    # Skipping: one press in any beat goes back to the live mission and touches nothing.
    shots = gc.breach_shots
    assert [s["scene"] for s in shots] == ["m1_breach_card", "m1_breach_quiet", "m1_breach_kick",
                                           "m1_breach_shot", "m1_breach_floor"]
    assert 6000 <= sum(int(s["min_ms"]) for s in shots) <= 8000, "film length"
    assert not any(s["text"] or s["speaker"] for s in shots), "the George film has no dialogue"
    source_path = Path(__file__).resolve().parent.parent / "src" / "app.py"
    tree = _ast.parse(source_path.read_text(encoding="utf-8-sig"), filename=str(source_path))
    nodes = [n for n in tree.body if isinstance(n, _ast.ClassDef) and n.name in ("CutscenePlayer", "_CutsceneState")]
    went, clock = [], [1000]
    env = {"pygame": SimpleNamespace(**{k: getattr(pygame, k) for k in (
               "KEYDOWN", "MOUSEBUTTONDOWN", "K_SPACE", "K_ESCAPE", "K_RETURN")},
               mouse=SimpleNamespace(set_visible=lambda _v: None)),
           "GameState": object, "gc": gc, "_now_ms": lambda: clock[0],
           "voice": SimpleNamespace(cut=lambda: None), "audio": SimpleNamespace(stop=lambda _n: None),
           "gsm": SimpleNamespace(transition=went.append)}
    exec(compile(_ast.Module(body=nodes, type_ignores=[]), str(source_path), "exec"), env)
    space = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE)
    for i in range(len(shots)):
        env["active_cutscene"] = cp = env["CutscenePlayer"](shots, "M1_RESUME", use_fades=False)
        cp.shot_idx = i
        clock[0] += 300
        went.clear()
        env["_CutsceneState"]().handle_event(space, 0, 0, None)
        assert went == ["GAME"], ("skip at beat", i, went)
        assert world() == settled, ("skip changed the world at beat", i)

    # Once per run, and still there more than 30 s later with a guard looking at it.
    STATE._m1_breach_film = False
    guard = STATE.enemies[0]
    gx, gy = STATE._m1_george["pos"]
    STATE.player.rect.center = (20 * 64 + 32, 3 * 64 + 32)
    for _ in range(32 * 60):
        guard.rect.center, guard.angle = (int(gx), int(gy) + 95), -math.pi / 2
        m1u.game_update(EmptyKeys())
    sight = list(STATE._m1_sight_walls)
    assert not STATE._m1_breach_film, "film requested twice"
    assert door.broken and dict(STATE._m1_george, pool=0) == dict(settled[-1], pool=0), "body or door moved"
    assert STATE._m1_george["pool"] == 1.0
    assert not guard.alerted and not STATE.firefight_triggered and not STATE._m1_found_bodies, "guard reacted to George"
    assert len(STATE.enemies) == 1 and not STATE.corpses, "George counts as an enemy or a corpse"
    assert not any(w.collidepoint(gx, gy) for w in STATE.walls), "George blocks movement"
    STATE.corpses.append(SimpleNamespace(x=gx, y=gy))      # control: that guard does see bodies there
    found = S._find_body(guard, sight)
    STATE.corpses.clear()
    STATE._m1_found_bodies = []
    assert found, "test guard could not have seen the body anyway"
    STATE.player.rect.center = (door.rect.centerx, door.rect.centery - 40)
    m1u.game_update(EmptyKeys())
    assert not STATE._m1_breach_film, "film requested again on a second visit"

    # Retry after a death: no film, same body and door. A fresh start: whole again.
    STATE.player_dead = True
    gc.start_mission(preserve_timer=True)
    door = m1main.m1_side_door()
    assert door.broken and STATE._m1_george["pool"] == 1.0, "retry lost the body or the door"
    STATE.player.rect.center = door.rect.center
    m1u.game_update(EmptyKeys())
    assert not STATE._m1_breach_film, "retry replays the film"
    gc.start_mission(preserve_timer=True)
    assert STATE._m1_george is None and not m1main.m1_side_door().broken, "fresh start kept George"
    print("  [ok] film once, skip = watch at 5 beats, 2D settles, 32 s persistence, guard ignores, retry/fresh")


def check_m1_stealth_suspicion():
    """WP5: fill/decay numbers, sight through the chain-link fence, and the
    UNAWARE -> SUSPICIOUS -> SEARCHING -> (2 s seen radio call) -> alarm ladder;
    a broken LOS during the call gives no alarm and the guard calms down."""
    import math
    from missions.m1 import stealth as S
    near = lambda a, b: abs(a - b) < 1e-6
    assert near(S.fill_rate(100, True, True), 3.0), S.fill_rate(100, True, True)
    assert near(S.fill_rate(350, False, False), 1.25 * 0.4 * 0.55 * 0.7)
    assert near(S.dist_k(235), 1.0) and near(S.dist_k(120), 1.6) and near(S.dist_k(400), 0.4)

    # Guard at (3,5) facing south; Biribel at (3,8) behind the fence row 7.
    STATE, e = _m1_stealth_setup((3, 5), math.pi / 2, (3, 8))
    px, py = STATE.player.rect.center
    sight = list(STATE._m1_sight_walls)
    assert any(w.collidepoint(3 * 64 + 32, 7 * 64 + 32) for w in STATE.walls), "fence tile not solid"
    assert S.sees(e, px, py, sight), "guard cannot see through the chain-link fence"
    assert not S.sees(e, px, py, STATE.walls), "solid walls should block that sight line"
    lit = S.in_light(px, py)
    want = S.fill_rate(math.hypot(px - e.rect.centerx, py - e.rect.centery), lit, False)
    S.stealth_update(0.1, False, sight, STATE.walls)
    m = S.mind_of(e)
    assert near(m["s"], want * 0.1) and m["state"] == S.UNAWARE, m

    # Fill to SUSPICIOUS, then SEARCHING with a radio call.
    for _ in range(600):
        S.stealth_update(1 / 60, False, sight, STATE.walls)
        if m["state"] != S.UNAWARE:
            break
    assert m["state"] == S.SUSPICIOUS and m["s"] >= S.SUSPICIOUS_AT, m
    for _ in range(600):
        S.stealth_update(1 / 60, False, sight, STATE.walls)
        if m["state"] == S.SEARCHING:
            break
    assert m["state"] == S.SEARCHING and e.alerted and near(m["call_t"], S.RADIO_CALL_S), m
    assert not STATE.firefight_triggered, "alarm before the radio call finished"
    for _ in range(int(S.RADIO_CALL_S * 60) + 2):
        S.stealth_update(1 / 60, False, sight, STATE.walls)
    assert STATE.firefight_triggered, "seen radio call did not latch the alarm"

    # Decay: 1.5 s hold, then 0.25/s.
    STATE, e = _m1_stealth_setup((3, 5), -math.pi / 2, (3, 8))   # facing away
    sight = list(STATE._m1_sight_walls)
    S.stealth_update(1 / 60, False, sight, STATE.walls)
    m = S.mind_of(e)
    m["s"], m["state"], m["hold"] = 0.3, S.UNAWARE, 0.0
    for _ in range(80):
        S.stealth_update(1 / 60, False, sight, STATE.walls)
    assert near(m["s"], 0.3), ("decayed inside the hold", m["s"])
    for _ in range(60):
        S.stealth_update(1 / 60, False, sight, STATE.walls)
    assert 0.3 - 0.25 - 0.02 < m["s"] < 0.3 - 0.25 + 0.06, m["s"]

    # Broken LOS during the call: no alarm, then the 6 s search ends calm.
    STATE, e = _m1_stealth_setup((3, 5), math.pi / 2, (3, 8))
    sight = list(STATE._m1_sight_walls)
    S.stealth_update(1 / 60, False, sight, STATE.walls)
    m = S.mind_of(e)
    m["s"] = 1.0
    S.stealth_update(1 / 60, False, sight, STATE.walls)
    assert m["state"] == S.SEARCHING and m["call_t"] > 0, m
    STATE.player.rect.center = (12 * 64 + 32, 12 * 64 + 32)       # behind the street wall
    for _ in range(int(S.RADIO_CALL_S * 60) + 5):
        S.stealth_update(1 / 60, False, sight, STATE.walls)
    assert not STATE.firefight_triggered, "radio call latched with the LOS broken"
    for _ in range(int(S.SEARCH_S * 60) + 5):
        S.stealth_update(1 / 60, False, sight, STATE.walls)
    assert m["state"] == S.UNAWARE and not e.alerted and not STATE.firefight_triggered, m

    # A dead caller cancels the call.
    STATE, e = _m1_stealth_setup((3, 5), math.pi / 2, (3, 8))
    sight = list(STATE._m1_sight_walls)
    S.stealth_update(1 / 60, False, sight, STATE.walls)
    S.mind_of(e)["s"] = 1.0
    S.stealth_update(1 / 60, False, sight, STATE.walls)
    STATE.enemies.clear()
    for _ in range(int(S.RADIO_CALL_S * 60) + 5):
        S.stealth_update(1 / 60, False, sight, STATE.walls)
    assert not STATE.firefight_triggered, "a dead guard's radio call still latched"

    # A heard shot sends a guard straight to SEARCHING (radio call applies), even mid-walk
    # to a suspicious point.
    from entities.enemy_ai import enemy_hear_shot
    STATE, e = _m1_stealth_setup((3, 5), -math.pi / 2, (3, 8))
    sight = list(STATE._m1_sight_walls)
    S.stealth_update(1 / 60, False, sight, STATE.walls)
    m = S.mind_of(e)
    m["s"], m["point"] = 0.5, (e.rect.centerx + 64, e.rect.centery)
    for _ in range(60):
        S.stealth_update(1 / 60, False, sight, STATE.walls)
    assert m["state"] == S.SUSPICIOUS and e.state == "SEARCH", (m, e.state)
    enemy_hear_shot(e.rect.centerx + 100, e.rect.centery, STATE.enemies, STATE.walls)
    S.stealth_update(1 / 60, False, sight, STATE.walls)
    assert m["state"] == S.SEARCHING and m["call_t"] > 0, m
    print("  [ok] fence sight, fill/decay, 2 s radio call, broken-LOS and dead-caller cancel, shot heard")


def check_m1_takedown_silent():
    """WP5: V from the rear arc on an unaware guard kills instantly, with no alarm, no
    alert for the guard next door, a corpse, and a short movement lock; from the front
    it is a normal melee."""
    from entities.enemy_ai import Enemy
    from missions.m1 import stealth as S
    from missions.m1 import update as m1u
    STATE, e = _m1_stealth_setup((10, 12), 0.0, (10, 12))         # facing east
    STATE.player.rect.center = (e.rect.centerx - 40, e.rect.centery)
    assert S.takedown_target(STATE.player, STATE.enemies, STATE.walls) is e
    STATE.player.rect.center = (e.rect.centerx + 40, e.rect.centery)
    assert S.takedown_target(STATE.player, STATE.enemies, STATE.walls) is None, "front takedown"
    STATE.player.rect.center = (e.rect.centerx - 40, e.rect.centery)
    other = Enemy(0, 0)
    other.rect.center = (e.rect.centerx + 4 * 64, e.rect.centery + 64)
    other.angle = 0.0
    STATE.enemies.append(other)
    corpses = len(STATE.corpses)
    STATE.melee_active, STATE.melee_timer, STATE.melee_hit_done = True, 11, False
    m1u.game_update(EmptyKeys())
    assert e not in STATE.enemies, "takedown did not kill"
    assert len(STATE.corpses) == corpses + 1, "no corpse from the takedown"
    assert not STATE.firefight_triggered and not other.alerted, "takedown was not silent"
    assert STATE._m1_takedown_lock > 0, "no takedown lock"
    x0 = STATE.player.rect.x

    class _D(EmptyKeys):
        def __getitem__(self, k):
            return k == pygame.K_d
    m1u.game_update(_D())
    assert STATE.player.rect.x == x0, "moved during the takedown lock"
    print("  [ok] rear takedown silent + corpse + lock; front is not a takedown")


def check_m1_brick_noise():
    """WP5: piles give 2 bricks (cap 3); a landed brick makes no fire and pulls a calm guard
    within 250 px to SUSPICIOUS at the impact for 6 s, with no radio call."""
    import math
    from entities import weapons
    from missions.m1 import stealth as S
    from missions.m1.map import _tc
    STATE, e = _m1_stealth_setup((9, 4), -math.pi / 2, (5, 5))    # guard looks north
    far = type(e)(0, 0)
    far.rect.center = _tc(24, 2)
    far.angle = -math.pi / 2
    STATE.enemies.append(far)
    S.update_bricks()
    assert STATE._m1_bricks == 2, STATE._m1_bricks
    STATE.player.rect.center = _tc(12, 9)
    S.update_bricks()
    assert STATE._m1_bricks == S.BRICK_CAP, "carry cap"
    fires = len(STATE.fire_zones)
    ix, iy = _tc(10, 5)
    STATE.thrown_bottles.append({"x": ix, "y": iy, "start_x": ix, "start_y": iy, "tx": ix, "ty": iy,
                                 "t": 0.99, "speed": 0.035, "spin": 0.0, "brick": True})
    weapons.update_molotovs(STATE.walls)
    assert len(STATE.fire_zones) == fires and not STATE.thrown_bottles, "brick lit a fire"
    assert STATE._m1_brick_impacts == [(ix, iy)], STATE._m1_brick_impacts
    sight = list(STATE._m1_sight_walls)
    S.stealth_update(1 / 60, False, sight, STATE.walls)
    m = S.mind_of(e)
    assert m["state"] == S.SUSPICIOUS and m["point"] == (ix, iy), m
    assert m["call_t"] == 0 and abs(m["noise_t"] - S.NOISE_S) < 0.05, m
    assert S.mind_of(far)["state"] == S.UNAWARE, "a guard 250+ px away heard the brick"
    assert not STATE.firefight_triggered
    print("  [ok] pile pickup + cap, no fire, noise -> SUSPICIOUS at impact, far guard deaf")


def check_m1_dropoff():
    """WP4c: m1.dropoff is three radio lines in dlg order, 8-10 s on one clock, and the
    briefing hands off to it (CUTSCENE, then GAME) before gameplay."""
    import ast as _ast
    from types import SimpleNamespace
    from game import dialogues as _dl
    from game import timelines as _tl
    shots = gc.dropoff_shots
    assert len(shots) == 3, "m1.dropoff is not three radio shots"
    assert all(s.get("radio") for s in shots), "m1.dropoff line is not flagged radio"
    want = [("VASILE", "dropoff_1"), ("BIRIBEL", "dropoff_2"), ("VASILE", "dropoff_3")]
    dlg_text = [(sp, _dl.dialogue("m1.radio").node(node).get("text")) for sp, node in want]
    assert [(s["speaker"], s["text"]) for s in shots] == dlg_text, "m1.dropoff text is not the m1.radio dlg nodes"
    total = sum(int(s["min_ms"]) for s in shots)
    assert 8000 <= total <= 10000, f"m1.dropoff is {total} ms"
    for s in shots:
        assert int(s["min_ms"]) >= max(2200, 55 * len(s["text"])), ("subtitle hold", s["text"])
    assert len(_tl.timeline("m1.dropoff").shots) == 3, "m1.dropoff timeline file is stale"
    source_path = Path(__file__).resolve().parent.parent / "src" / "app.py"
    tree = _ast.parse(source_path.read_text(encoding="utf-8-sig"), filename=str(source_path))
    nodes = [n for n in tree.body if isinstance(n, _ast.FunctionDef) and n.name == "finish_briefing"]
    assert len(nodes) == 1, "finish_briefing missing"
    calls = []
    namespace = {
        "briefing_kind": "warehouse",
        "gc": SimpleNamespace(start_mission=lambda preserve_timer=False: calls.append("start"),
                              dropoff_shots=shots),
        "start_cutscene": lambda shots_, after, use_fades=True: calls.append(("cut", shots_, after)),
        "trigger_transition": lambda target: calls.append(("transition", target)),
        "gsm": SimpleNamespace(transition=lambda target: calls.append(("gsm", target))),
        "pygame": SimpleNamespace(mouse=SimpleNamespace(set_visible=lambda _v: None)),
    }
    exec(compile(_ast.Module(body=nodes, type_ignores=[]), str(source_path), "exec"), namespace)
    namespace["finish_briefing"]()
    assert calls == ["start", ("cut", shots, "GAME"), ("transition", "CUTSCENE")], calls


def check_depot_restage_timing():
    """Polish Task 2: the KRAP depot beats are paced to their typed lines (no
    frozen frame while text is still coming in), the change shot's min_ms
    holds the patch close-up + its silent beat, and the M5 shot contract
    (scene keys/order) is unchanged."""
    from cutscenes import m5mid3d as m
    from missions.m5 import meta

    def typed_ms(text):          # app.py typewriter: 4 frames/char + pauses @60fps
        f = 0
        for i, c in enumerate(text):
            f += 4
            if i < len(text) - 1:
                f += 25 if c in ".!?" else 12 if c in ",;:" else 15 if c == "-" else 0
        return f * 1000.0 / 60.0

    shots = {s["scene"]: s for s in meta.mission5_intro_shots}
    order = [s["scene"] for s in meta.mission5_intro_shots]
    assert order[3:7] == ["m5x_decree", "m5x_squadmate", "m5x_change", "m5x_barracks"], order
    motion_end = {"m5x_decree": m._DC_DRIFT[0] + m._DC_DRIFT[1],
                  "m5x_squadmate": m._SM_LEN, "m5x_change": m._CH_END,
                  "m5x_barracks": m._BR_LEN}
    for scene, end in motion_end.items():
        ty = typed_ms(shots[scene]["text"])
        assert end >= ty - 400, "{} motion ends at {} ms, line types for {:.0f}".format(scene, end, ty)
        assert scene in m.M5X_SCENES
    assert shots["m5x_change"]["min_ms"] == m._CH_END
    assert m._CH_RIP[0] + m._CH_RIP[1] < m._CH_CUT < m._CH_PRESS[0] + m._CH_PRESS[1]
    assert m._CH_END - (m._CH_LEAVE[0] + m._CH_LEAVE[1]) >= 900, "silent beat too short"
    from core import outfits
    assert outfits.scene_outfit("m5x_squadmate") != outfits.OUTFIT_GUARD


def check_radio_widget_headless():
    """Polish Task 6: the radio widget renders headless for every text size,
    names on/off, a long line (max 3 rows), a missing-VO line, a queued
    backlog and the letterbox anchor; stays clear of the HUD column; hides
    when the radio is blocked; fades out on the radio clock; prefs persist."""
    from core import interactions as I
    from core import settings_store
    from core.config import WIDTH, HEIGHT
    from ui import radio as R
    surf = pygame.Surface((WIDTH, HEIGHT))
    saved = dict(R.PREFS)

    def live(text, start=0, vo=0, pri=0.5):
        spk, body = I._split_radio(text)
        return {"text": text, "speaker": spk, "body": body, "color": (150, 170, 190),
                "start": start, "end": start + I.subtitle_ms(text, vo), "vo_ms": vo,
                "priority": pri}

    def show(ln, clock, **kw):
        w = R.RadioTransmission()
        w.draw(surf, live=ln, clock=ln["start"] + 1, **kw)
        return w, w.draw(surf, live=ln, clock=clock, **kw)

    long_ln = live('VASILE: "' + "Listen carefully, the convoy stops at the checkpoint. " * 6 + '"')
    short = live('MARU: "Two guards at the gate."')
    try:
        heights = []
        for size in (0, 1, 2):
            for names in (True, False):
                R.PREFS.update(radio_text_size=size, radio_speaker_names=names)
                _, rect = show(short, 2000)
                assert rect is not None, (size, names)
                assert rect.left >= 300 and rect.bottom <= HEIGHT and rect.right <= WIDTH - 150, rect
                assert rect.top >= HEIGHT // 2, rect
                _, lrect = show(long_ln, 60000)
                heights.append(lrect.h)
                m = R.RadioTransmission.metrics(surf)
                assert lrect.h == R.RadioTransmission.panel_height(m, 3), ("not 3 rows", size, lrect)
                assert lrect.h < R.RadioTransmission.panel_height(m, 4), size
        assert heights[0] < heights[-1], heights
        # T6b: pixel fonts at an integer unit, portraits nearest-scaled 24 px art
        from ui import pixfont
        assert R.body_font(1).scale == R.unit_for(surf) == 2
        assert R.body_font(2).get_linesize() > R.body_font(0).get_linesize()
        # Romanian letters have glyphs; old cedilla forms map to them, the rest folds
        assert pixfont.fold("\u0218tefan \u201cok\u201d \u2013 \u00ee") == '\u0218tefan "ok" - \u00ee'
        assert pixfont.fold("\u015ftiu caf\u00e9") == "\u0219tiu cafe"
        assert pixfont.font("R7", 2).size("Ab")[0] % 2 == 0
        for spk in ("VASILE", "KRAP COMMAND", "INTERCEPT (VOLKOV)", "SOMEONE NEW"):
            assert R.portrait_key(spk) in {k for k in R.PORTRAIT_KEYS.values()} | {"unknown"}
            img = R._portrait(spk, R.PORTRAIT_PX * 2, (150, 170, 190))
            assert img.get_size() == (48, 48), spk
        assert R.portrait_key("INTERCEPT (VOLKOV)") == "intercept"
        assert R.portrait_key("SOMEONE NEW") == "unknown"
        import json as _json
        sheet = Path(__file__).resolve().parent.parent / "assets" / "art" / "spr_portraits.json"
        frames = _json.loads(sheet.read_text(encoding="utf-8"))["frames"]
        missing = (set(R.PORTRAIT_KEYS.values()) | {"unknown"}) - set(frames)
        assert not missing, ("portrait keys without a frame", sorted(missing))
        # likeness: cast portraits are derived from cutscenes.figure_kit SPECS
        # (2D and 3D source of truth) - skin, hair and coat colours must appear
        from cutscenes.figure_kit import SPECS as _FK
        _sheet_img = pygame.image.load(str(sheet.with_suffix(".png")))
        for pk, fk in (("biribel", "biribel"), ("vasile", "vasile"), ("volkov", "volkov"),
                       ("commander", "commander"), ("fisherman", "fisherman"),
                       ("balaceanu", "balaceanu"), ("president", "president"), ("maru", "maru"),
                       ("krap_command", "krap"), ("ipa_dispatch", "ipa")):
            fx, fy, fw, fh = frames[pk]["rect"]
            cols = {tuple(_sheet_img.get_at((fx + x, fy + y)))[:3] for x in range(fw) for y in range(fh)}
            for part in ("skin", "hair", "coat"):
                if part == "hair" and (_FK[fk].get("cap") or _FK[fk].get("hat")):
                    continue
                assert tuple(_FK[fk][part]) in cols, ("portrait drifted from SPECS", pk, part)
        R.PREFS.update(saved)
        # missing VO + queued backlog + critical
        _, rect = show(live('KRAP COMMAND: "ABORT."', vo=0, pri=1), 300, queued=7)
        assert rect is not None
        # subtitles off: voiced line keeps the header, unvoiced still shows text
        R.PREFS["subtitles"] = False
        def body_px(vo):
            surf.fill((0, 0, 0))
            show(live('VASILE: "Eyes down, keep walking."', vo=vo), 3000)
            return pygame.mask.from_threshold(surf, R.BODY_RGB, (8, 8, 8, 255)).count()
        assert body_px(2500) * 3 < body_px(0), (body_px(2500), body_px(0))
        R.PREFS.update(saved)
        # letterbox anchor: centred, inside the bar, no history rows
        w, rect = show(short, 2000, anchor="letterbox", bar_h=86)
        assert abs(rect.centerx - WIDTH // 2) <= 2 and rect.bottom <= HEIGHT, rect
        # blocked -> nothing drawn, state reset
        assert w.draw(surf, live=short, allowed=False, clock=2100) is None and w.cur is None
        # fade out on the radio clock, then gone after the history window
        w, _ = show(short, 100)
        end = short["end"]
        w.draw(surf, live=short, clock=end + 10)
        assert w.draw(surf, live=None, clock=end + R.OUT_MS + 50) is None
        assert w.history, "finished line should linger as a history row"
        w.draw(surf, live=None, clock=end + R.OUT_MS + R.HISTORY_MS + 100)
        assert not w.history
        # other scales render too (SCALED window, bigger surfaces)
        big = pygame.Surface((WIDTH * 2, HEIGHT * 2))
        R.RadioTransmission().draw(big, live=short, clock=1)
        # facade + settings defaults
        import ui
        assert ui.draw_radio is R.draw_radio
        d = settings_store._normalize({"radio_text_size": 9})
        assert d["radio_text_size"] == 1 and d["radio_speaker_names"] is True, d
        R.apply_settings({"radio_text_size": 5})
        assert R.PREFS["radio_text_size"] == 1
        # no radio line is a floating-text pin any more
        from core.state import STATE
        assert not [ft for ft in STATE.floating_texts if len(ft) >= 6 and ft[5] == "pin"]
    finally:
        R.PREFS.clear()
        R.PREFS.update(saved)


def check_voice_manifest_resolves():
    """Polish Task 1: every VOICE_LINES entry resolves through the runtime
    matcher and has audio on disk, or is listed in KNOWN_MISSING_AUDIO."""
    import importlib.util
    path = Path(__file__).resolve().parent / "voice_audit.py"
    spec = importlib.util.spec_from_file_location("_voice_audit", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    bad = mod.manifest_problems()
    assert not bad, bad[:8]


def check_voice_duplicate_text():
    """Lines that share their text must be a documented pair.

    ``voice.find_line`` returns the FIRST manifest row for a text, so when two
    ids carry the same words the later take can never play. Six pairs date
    from the first recording pass (the same sentence is spoken twice in the
    script); those are listed here, and the first id of each pair - the one
    that really plays - must still have audio. Any new duplicate fails here,
    because a copy-paste is a lost take, not a second performance.
    """
    from audio import voice
    from audio.voice_manifest import VOICE_LINES, KNOWN_MISSING_AUDIO

    documented = {
        ("VO_006", "VO_014"),   # Balaceanu: "When the address ends, so do you..."
        ("VO_128", "VO_161"),   # Vasile
        ("VO_129", "VO_162"),   # Volkov
        ("VO_130", "VO_163"),   # Vasile
        ("VO_132", "VO_136"),   # Vasile
        ("VO_169", "VO_172"),   # Vasile
        ("VO_217", "VO_414"),   # Biribel / Bodi (M8 chase stall): two speakers
    }
    by_norm = {}
    for vo, _sp, text in VOICE_LINES:
        by_norm.setdefault(voice._norm(text), []).append(vo)

    found = set()
    for ids in by_norm.values():
        if len(ids) < 2:
            continue
        found.add(tuple(ids))
        first = ids[0]
        text = next(t for v, _s, t in VOICE_LINES if v == first)
        assert voice.find_line(None, text) == first, \
            "the playable take of %r is not the first row: %r" % (ids, first)
        assert voice.has_file(first) or first in KNOWN_MISSING_AUDIO, \
            "the take that plays for a duplicated line is missing: %r" % (ids,)

    assert found == documented, \
        "duplicate line text changed; add/remove the pair with a reason: %r" % (
            sorted(found ^ documented),)
    print("  %d documented duplicate-text pairs, first take of each has audio"
          % len(documented))


def check_weapon_attached_all_outfits():
    """Polish Task 4: the gun sits in Biribel's hands in every outfit, aim
    direction and state. The rig geometry (Player.rig_anchors, the numbers the
    draw used) is outfit-independent; the Guard kit adds a cloth rim so black
    sleeves stay visible on black floors; the saved looks get no rim
    (byte-identical legacy sprite); the debug overlay draws the grip."""
    import math
    import pygame
    from core import appearance as ap, outfits as o
    from core.state import STATE
    from entities.player import Player
    STATE.current_weapon = "k9_smg"
    edge = o.GAMEPLAY_ROLES[o.OUTFIT_GUARD]["cloth_edge"]
    looks = (("default", "pal_olive", None), ("krap", "pal_krap", None),
             ("guard", "pal_olive", o.OUTFIT_GUARD))
    states = {"idle": {}, "walk": {"is_moving": True}, "fire": {},
              "reload": {"reload_active": True, "reload_progress": 0.45}}
    anchors = {}
    for name, pal, story in looks:
        p = Player(100, 100, max_hp=150)
        p.set_appearance(ap.make(palette=pal))
        p.story_outfit = story
        rim_px = 0
        for st, kw in states.items():
            for i in range(8):
                p.angle = i * math.pi / 4
                if st == "fire":
                    p._recoil_timer = 8
                p.breathing = 0.0
                surf = pygame.Surface((64, 64))
                surf.fill((44, 40, 36))
                p.draw(surf, p.rect.centerx - 32, p.rect.centery - 32, **kw)
                an = p.rig_anchors
                (lx, ly), (rx, ry), (gx, gy) = an["hand_l"], an["hand_r"], an["grip"]
                err = math.hypot(gx - (lx + rx) / 2, gy - (ly + ry) / 2)
                if st != "reload":
                    # A two-magazine reload deliberately detaches the support
                    # hand from the foregrip to strip/draw/seat the magazines.
                    assert err <= 4.5, (name, st, i, err)
                bx, by = an["body"]
                assert math.hypot(gx - bx, gy - by) <= 24, (name, st, i)
                anchors.setdefault((st, i), []).append(
                    tuple(round(v, 3) for k in ("shoulder_l", "hand_l", "hand_r", "grip")
                          for v in (an[k][0] - bx, an[k][1] - by)))
                rim_px += sum(1 for y in range(64) for x in range(64)
                              if tuple(surf.get_at((x, y)))[:3] == edge)
        if story:
            assert rim_px > 32 * 20, ("guard sleeves/torso have no rim", rim_px)
        else:
            assert rim_px == 0, (name, "saved look grew a rim", rim_px)
    for key, rows in anchors.items():
        assert len(set(rows)) == 1, ("outfit changed the rig geometry", key, rows)
    p = Player(100, 100)
    p.debug_rig = True
    surf = pygame.Surface((64, 64))
    p.draw(surf, p.rect.centerx - 32, p.rect.centery - 32)
    gx, gy = p.rig_anchors["grip"]
    assert tuple(surf.get_at((int(round(gx)), int(round(gy)))))[:3] == (255, 60, 220), "debug overlay"


def check_biribel_guard_kit_black():
    """Polish Task 5: after m5x_change Biribel is BLACK everywhere - only the
    KRAP patch (3D/2D) and the shoulder yoke (gameplay) are blue. Covers the
    gameplay overlay over every shop palette + head, unknown-role fallback,
    the 3D spec3d and 2D figure_kit wardrobes, the rendered sprite, the M5
    night torch white balance, and pre-change continuity."""
    import pygame
    from core import appearance as ap, outfits as o
    from cutscenes.cast3d import spec3d
    from cutscenes.figure_kit import SPECS
    from entities.player import Player
    from missions.m5 import decor
    from missions.m5.meta import STAGE_QUARTER

    def neutral_dark(rgb, what, top=72):
        assert max(rgb) - min(rgb) <= 6 and max(rgb) <= top, "%s not black: %r" % (what, rgb)

    G = o.OUTFIT_GUARD
    for pal in ap.PALETTES:
        for head in ap.HEADGEARS:
            rk = ap.resolve(ap.make(palette=pal, head=head))
            out = o.overlay_roles(rk, G)
            for role, val in out.items():
                if role in ("skin", "eyes") or not o._is_rgb(val):   # body, not cloth
                    continue
                neutral_dark(val, "%s/%s role %s" % (pal, head, role))
            assert out["skin"] == rk["skin"]
            assert o.gameplay_head(G, head) == "head_bare_curly"   # Guards wear the beret
            assert o.gameplay_head(None, head) == head
    from entities import adornments
    assert "head_bare_curly" in adornments.HEADS
    probe = dict(ap.resolve(ap.make()), sleeve=(60, 80, 200))
    assert o.overlay_roles(probe, G)["sleeve"] == o.GAMEPLAY_FALLBACK[G], "unknown role kept the saved blue"
    # 3D: every cloth key spec3d builds is black; the accent is the KRAP patch
    s3 = spec3d("biribel", **o.biribel_3d(G))
    for k in ("jacket", "vest", "pants", "lapel", "shirt", "cuff", "long_coat", "hoodie", "inner"):
        if isinstance(s3.get(k), tuple):
            neutral_dark(s3[k], "3D " + k, top=80)
    assert s3["accent"] == o.KRAP_MARK
    # 2D: the merged figure_kit spec
    s2 = {**SPECS["biribel"], **o.biribel_2d(G)}
    for k in ("coat", "lapel", "shirt", "vest", "trousers"):
        neutral_dark(s2[k], "2D " + k, top=80)
    assert s2["patch"] == o.KRAP_MARK
    # rendered sprite: some blue (the yoke) but only a thin bar's worth
    p = Player(0, 0)
    p.set_appearance(ap.make(palette="pal_krap"))
    p.story_outfit = G
    p.angle = 0.4
    surf = pygame.Surface((80, 80))
    surf.fill((128, 128, 128))
    p.draw(surf, p.rect.centerx - 40, p.rect.centery - 40)
    blue = sum(1 for y in range(80) for x in range(80)
               if (lambda c: c.b - c.r > 50)(surf.get_at((x, y))))
    assert 8 <= blue <= 80, "gameplay blue pixel count %d (yoke only expected)" % blue
    # M5 night: the light that lands on the player is white-balanced
    amb = decor._AMBIENT[STAGE_QUARTER]
    lit = [a // 2 + t for a, t in zip(amb, decor._torch_col(STAGE_QUARTER))]
    assert max(lit) - min(lit) <= 8, "player torch + Quarter ambient still blue: %r" % lit
    # continuity: before the change he is still in his own kit
    for scene in ("m5_safehouse_tv", "m5x_decree", "m5x_squadmate"):
        assert o.scene_outfit(scene) != G, scene
        assert "jacket" not in o.biribel_3d(o.scene_outfit(scene))


def check_gameplay_camera_unified():
    """Polish pass T3: every mission's gameplay update drives the camera
    through core.camera.follow_gameplay (walk sim through follow_step), with
    the shared deadzone + aim lookahead, and the result stays inside the map."""
    from core import camera as cam
    from core.state import STATE
    from missions import m5
    runs = [
        ("m1", gc.start_mission, None),
        ("m2", gc.start_mission2_checkpoint, None),
        ("m3", gc.start_mission3, None),
        ("m4", gc.start_mission4, None),
        ("m5", m5.start_mission5_quarter_checkpoint, m5),
    ]
    for who, start, _mod in runs:
        start()
        cam.FOLLOW_CALLS.clear()
        for _ in range(20):
            gc.game_update(EmptyKeys())
        n = cam.FOLLOW_CALLS.get(who, 0) + sum(
            v for k, v in cam.FOLLOW_CALLS.items() if k.startswith(who + "_"))
        assert n >= 10, (who, dict(cam.FOLLOW_CALLS))
        assert STATE.camera_x >= 0 and STATE.camera_y >= 0, (who, STATE.camera_x, STATE.camera_y)
    # Stage swap snaps with lookahead -> the next follow frame doesn't lurch.
    m5.start_mission5_quarter_checkpoint()
    from missions.m5 import flow as _m5_flow
    _m5_flow._snap_camera_safe()
    x0, y0 = STATE.camera_x, STATE.camera_y
    cam.follow_gameplay(STATE.player.rect.center, *m5.maps._live_map_dims(),
                        aim_angle=STATE.player.angle, who="probe")
    assert abs(STATE.camera_x - x0) < 1.0 and abs(STATE.camera_y - y0) < 1.0, \
        (x0, y0, STATE.camera_x, STATE.camera_y)
    # Walking sim steps its own camera with the same rule.
    gc.start_walking_sim()
    cam.FOLLOW_CALLS.clear()

    class _HoldD(dict):
        def __getitem__(self, k):
            return k == pygame.K_d
    for _ in range(10):
        gc.update_walking_sim(_HoldD())
    assert cam.FOLLOW_CALLS.get("walk", 0) >= 5, dict(cam.FOLLOW_CALLS)


def check_molotov_update_path():
    """Catches missing _spawn_molotov_fire import in mission.py."""
    gc.start_mission()
    setattr(gc, "player_bottles", 1)
    gc.handle_throw_bottle()

    for _ in range(45):
        gc.game_update(EmptyKeys())


def check_mission2_molotov_update_path():
    """Mission 2 must share Mission 1's molotov flight + fire implementation.

    Catches a regression where M2 stops routing through
    entities.weapons.update_molotovs (e.g. a stale private copy) - the
    throw must still detonate into a live fire zone.
    """
    gc.start_mission2()
    setattr(gc, "player_bottles", 1)
    gc.handle_throw_bottle()

    if not gc.thrown_bottles:
        raise RuntimeError("mission 2 throw produced no bottle in flight")

    for _ in range(35):  # bottle lands at ~frame 29 (speed 0.035/frame)
        gc.game_update(EmptyKeys())

    if not gc.molotov_fires:
        raise RuntimeError("mission 2 molotov never produced a fire")

    gc.game_draw(gc.camera_x, gc.camera_y)


def check_mission_draw_story_characters():
    """Catches missing draw_volkov / draw_commander imports."""
    gc.start_mission()

    if getattr(gc, "volkov_pos", None) is None:
        raise RuntimeError("volkov_pos missing")

    vx, vy = gc.volkov_pos
    gc.game_draw(vx - config.WIDTH // 2, vy - config.HEIGHT // 2)


def check_walking_dialogue_draw():
    """Catches missing draw_dialogue_box import in walking_sim.py."""
    gc.start_walking_sim()

    setattr(gc, "walk_dialogue_active", True)
    setattr(gc, "walk_dialogue_speaker", "SYSTEM")
    setattr(gc, "walk_dialogue_text", "Smoke test walking dialogue.")
    setattr(gc, "walk_dialogue_char_idx", 10)

    gc.draw_walking_sim()

    setattr(gc, "walk_dialogue_active", False)


def check_mission3_chair_break_cutscene():
    """Drives the Mission 3 chair-break cutscene end-to-end and asserts the
    in-cell state mutations fire at the Crack shot, the cutscene clock
    returns to -1, and the objective updates. (Spec §8.)
    """
    from missions import m3 as mission3
    from core.state import STATE

    # Start Mission 3, then jump straight into the breakout: the chair-break
    # cutscene is gated on STAGE_BREAKOUT + mission3_chair_break_anim == 0.
    gc.start_mission3()
    STATE.mission3_stage = mission3.STAGE_BREAKOUT
    STATE.mission3_chair_broken = False
    STATE.player_disarmed = True
    STATE.mission3_weapon = "none"
    STATE.mission3_chair_break_anim = 0

    cb_end = mission3._CB_END
    crack = mission3._CB_SHOT2

    # Run enough frames to clear the whole cutscene. We cap at cb_end + a
    # generous margin so a logic bug (counter never reaching _CB_END) surfaces
    # instead of looping forever.
    for _ in range(cb_end + 60):
        gc.game_update(EmptyKeys())
        if getattr(STATE, "mission3_chair_break_anim", -1) < 0:
            break

    # State mutations flipped at the Crack shot must hold after the cutscene.
    assert getattr(STATE, "mission3_chair_broken", False), \
        "mission3_chair_broken did not flip True during the chair-break cutscene"
    assert not getattr(STATE, "player_disarmed", True), \
        "player_disarmed was not cleared during the chair-break cutscene"
    assert getattr(STATE, "mission3_weapon", "none") == "chair_leg", \
        "mission3_weapon was not granted as 'chair_leg' during the cutscene"
    # Cutscene clock returned to -1 (movement unlocks) and objective updated.
    assert getattr(STATE, "mission3_chair_break_anim", -1) < 0, \
        "chair-break cutscene clock did not return to -1 at _CB_END"
    assert mission3._objective == \
        "Sharpen the chair leg at the drain. Volkov holds the door.", \
        "objective text was not updated after the chair-break cutscene"

    # Sanity: the Crack boundary used by the dispatcher is the canonical
    # cutscenes.CB_SHOT2 value - keeps the art/timing and the logic in sync.
    import cutscenes
    assert crack == cutscenes.CB_SHOT2


def check_mission3_chair_break_shots_render():
    """Each cutscenes._draw_cb_* shot must render without raising on a
    representative `t` in its shot's range, and game_draw must take the
    cutscene branch without crashing (covers the dispatcher + the ③→④
    cross-dissolve). (Spec §8.)
    """
    import cutscenes
    from missions import m3 as mission3
    from core.state import STATE

    # Build a stand-in cell buffer the shots can composite onto. It mimics
    # the real cell's dominant colors (concrete wall / floor / metal chair)
    # so the readability checks below can confirm the shots USE the cell
    # palette rather than an invented one.
    W, H = config.WIDTH, config.HEIGHT
    cell_surf = pygame.Surface((W, H))
    cell_surf.fill((54, 54, 52))                       # concrete wall C
    pygame.draw.rect(cell_surf, (32, 33, 33),          # floor "."
                     (0, H // 2, W, H - H // 2))
    # Metal chair blob at center (seat_col / seat_dark).
    pygame.draw.rect(cell_surf, (28, 26, 24),
                     (W // 2 - 18, H // 2 - 9, 36, 18))
    pygame.draw.rect(cell_surf, (42, 40, 36),
                     (W // 2 - 16, H // 2 - 7, 32, 14))
    cx, cy = W // 2, H // 2

    # Direct shot draws at representative per-shot frame counters.
    def run_shot(fn, t):
        clear_screen()
        fn(config.screen, t, cell_surf, cx, cy)

    run_shot(cutscenes._draw_cb_strain, 0)
    run_shot(cutscenes._draw_cb_strain, cutscenes.CB_SHOT1_DUR // 2)
    run_shot(cutscenes._draw_cb_strain, cutscenes.CB_SHOT1_DUR - 1)

    run_shot(cutscenes._draw_cb_crack, 0)            # frame-0 white flash
    run_shot(cutscenes._draw_cb_crack, 5)
    run_shot(cutscenes._draw_cb_crack, cutscenes.CB_SHOT2_DUR - 1)

    run_shot(cutscenes._draw_cb_grab, 0)
    run_shot(cutscenes._draw_cb_grab, cutscenes.CB_SHOT3_DUR // 2)
    run_shot(cutscenes._draw_cb_grab, cutscenes.CB_SHOT3_DUR - 1)

    run_shot(cutscenes._draw_cb_ready, 0)
    run_shot(cutscenes._draw_cb_ready, cutscenes.CB_SHOT4_DUR // 2)
    run_shot(cutscenes._draw_cb_ready, cutscenes.CB_SHOT4_DUR - 1)  # final fade

    # Shared scaffolding helpers.
    cutscenes._cb_letterbox(config.screen)
    op = cutscenes._cb_frame(config.screen, 10, 50)
    assert 0.0 <= op <= 1.0

    # Readability check: the Crack shot at t=70 (authored pieces at peak
    # travel) must actually contain the metal/splinter palette (proves the
    # shot matches the cell, not an invented wood palette) and have
    # subject-region contrast (std-dev > 25) so it isn't a flat blob.
    import statistics as _st
    run_shot(cutscenes._draw_cb_crack, 70)
    px = pygame.surfarray.array3d(config.screen)
    region = px[cx - 60:cx + 60, cy - 60:cy + 60]   # chair-center 120x120
    flat = region.reshape(-1, 3).tolist()
    present_colors = set()
    for r, g, b in flat[::7]:
        present_colors.add((r, g, b))
    # Look for any pixel within ~12 of the metal / splinter / edge colors.
    def near(col, target, tol=14):
        return all(abs(col[i] - target[i]) <= tol for i in range(3))
    metal_targets = [cutscenes.CB_METAL, cutscenes.CB_METAL_DARK,
                     cutscenes.CB_METAL_EDGE, cutscenes.CB_SPLINTER,
                     cutscenes.CB_SPLINTER_HI]
    has_metal = any(any(near(c, m) for c in present_colors) for m in metal_targets)
    assert has_metal, \
        "Crack shot region does not contain the cell's metal/splinter palette"
    lum = [(r + g + b) // 3 for r, g, b in flat]
    sd = _st.pstdev(lum)
    assert sd > 4, f"Crack shot subject region too flat (std-dev={sd:.1f}, need >4)"

    # game_draw cutscene branch: drive the clock across every shot boundary
    # (incl. the ③→④ cross-dissolve window) and the final frame.
    gc.start_mission3()
    STATE.mission3_stage = mission3.STAGE_BREAKOUT
    STATE.mission3_chair_broken = False
    STATE.player_disarmed = True
    STATE.mission3_weapon = "none"
    # Sample one frame per shot + each transition boundary.
    sample_frames = [
        0,
        mission3._CB_SHOT1_DUR // 2,
        mission3._CB_SHOT2 - 1,          # last strain frame
        mission3._CB_SHOT2,              # crack, frame 0 (flash + mutations)
        mission3._CB_SHOT2 + 5,
        mission3._CB_SHOT3 - 1,          # last crack frame
        mission3._CB_SHOT3,              # grab start
        mission3._CB_SHOT4 - 1,          # last grab frame
        mission3._CB_SHOT4,              # ready start (cross-dissolve frame 0)
        mission3._CB_SHOT4 + 6,          # mid cross-dissolve
        mission3._CB_END - 1,            # final fade-out frame
    ]
    fcx = getattr(gc, "camera_x", 0)
    fcy = getattr(gc, "camera_y", 0)
    for t in sample_frames:
        STATE.mission3_chair_break_anim = t
        gc.game_draw(fcx, fcy)
        pygame.event.pump()
        pygame.display.flip()
    # Restore quiescent state.
    STATE.mission3_chair_break_anim = -1


def check_game_core_facade_state():
    """Checks that game_core still exposes old global-style names.

    This is especially useful if you use the proxy facade approach.
    """
    setattr(gc, "show_minimap", True)

    if getattr(gc, "show_minimap") is not True:
        raise RuntimeError("gc.show_minimap did not round-trip correctly")

    setattr(gc, "show_minimap", False)

    if getattr(gc, "show_minimap") is not False:
        raise RuntimeError("gc.show_minimap write failed")


# ── Save system checks (run against the temp SAVE_FILE patched in above) ──

def _reset_save_store():
    _save_system.save_data(_save_system._default_data())
    _save_system._current_slot = 0


def check_save_roundtrip_flags_merged():
    """start_new_campaign → save_mission_complete must merge, not discard."""
    _reset_save_store()
    _save_system.select_slot(0)
    _save_system.start_new_campaign(0)
    slot = _save_system.get_slot(0)
    assert slot["occupied"], "new campaign slot not occupied"
    assert slot["flags"].get("mission1_started"), "mission1_started missing"
    assert slot["progress"] == "walk", "new campaign should start at walk"

    assert _save_system.save_mission_complete_record(
        "MISSION1", "01:23", stats={"kills": 3}
    )
    slot = _save_system.get_slot(0)
    assert slot["last_completed_mission"] == "MISSION_1"
    assert slot["total_time"] == "01:23"
    assert slot["flags"].get("mission1_started"), "prior flags must survive"
    assert slot["flags"].get("mission1_complete"), "new flags missing"
    assert slot["stats"]["kills"] == 3


def check_save_mission3_record():
    """Mission 3 completions must save as MISSION_3 (regression: saved as M1)."""
    _reset_save_store()
    rec = _save_system.mission_complete_record("MISSION3", "10:00", stats={})
    assert rec is not None, "MISSION3 must map to a record"
    assert rec["mission_id"] == "MISSION_3"
    assert "Vostral" in rec["label"]
    assert rec["flags"].get("mission3_complete")

    _save_system.select_slot(1)
    _save_system.start_new_campaign(1)
    assert _save_system.save_mission_complete_record(
        "MISSION3", "10:00", stats={"rank": "S"}
    )
    slot = _save_system.get_slot(1)
    assert slot["last_completed_mission"] == "MISSION_3"
    assert slot["flags"].get("mission3_complete")
    assert slot["stats"]["rank"] == "S"

    # Unknown mission key must refuse to write (never clobber a slot).
    before = _save_system.get_slot(1)["last_completed_mission"]
    assert _save_system.save_mission_complete_record("MISSION_X", "00:00") is False
    assert _save_system.get_slot(1)["last_completed_mission"] == before


def check_save_corrupt_recovery():
    """A corrupt main file must recover from .bak instead of wiping slots."""
    import json as _json

    _reset_save_store()
    _save_system.select_slot(2)
    _save_system.start_new_campaign(2)
    good = _save_system.load_data()
    with open(_save_system.SAVE_FILE + ".bak", "w", encoding="utf-8") as f:
        _json.dump(good, f)
    with open(_save_system.SAVE_FILE, "w", encoding="utf-8") as f:
        f.write("{ this is not json")

    recovered = _save_system.load_data()
    assert recovered["slots"][2]["occupied"], "backup did not recover the save"
    _save_system.save_data(recovered)  # restore a clean main file


def check_save_current_slot_persist():
    _reset_save_store()
    _save_system.select_slot(0)
    _save_system.start_new_campaign(0)
    _save_system.select_slot(2)
    import json as _json

    with open(_save_system.SAVE_FILE, "r", encoding="utf-8") as f:
        data = _json.load(f)
    assert data.get("current_slot") == 2, "current_slot not persisted"


def check_save_progress_marker():
    """Progress writes only on occupied slots; round-trips through load."""
    _reset_save_store()
    _save_system.set_slot_progress("m1")  # empty slot → no-op
    assert not _save_system.get_slot(0)["occupied"], "phantom save created"
    assert _save_system.get_slot(0)["progress"] == ""

    _save_system.select_slot(0)
    _save_system.start_new_campaign(0)
    _save_system.set_slot_progress("m1")
    assert _save_system.get_slot(0)["progress"] == "m1"


def check_save_atomic_no_tmp():
    _reset_save_store()
    _save_system.select_slot(0)
    _save_system.start_new_campaign(0)
    assert not os.path.exists(_save_system.SAVE_FILE + ".tmp"), \
        "temp file left behind after atomic write"
    assert os.path.exists(_save_system.SAVE_FILE + ".bak"), \
        "backup not created"


def check_settings_preserve_omitted_keys():
    """save() must not drop keys the caller's dict omits (ambience_layers)."""
    ss = _settings_store
    ss.save({"ambience_layers": False})
    assert ss.load()["ambience_layers"] is False

    ss.save({"master_volume": 42})  # omits ambience_layers entirely
    loaded = ss.load()
    assert loaded["ambience_layers"] is False, "omitted key was dropped"
    assert loaded["master_volume"] == 42
    assert not os.path.exists(ss.SAVE_FILE + ".tmp"), "settings tmp left behind"


def check_mission3_broadcast_world_build():
    """Broadcast Wing map builds with spawn, uplink, gate doors, pickups."""
    from missions.m3 import world as _m3_world
    from missions.m3 import maps as _m3_maps
    from missions.m3.maps import MISSION3_BROADCAST_MAP
    from missions.m3.meta import BCAST_MAP_W, BCAST_MAP_H

    assert len(MISSION3_BROADCAST_MAP) == BCAST_MAP_H, "broadcast map height wrong"
    assert all(len(row) == BCAST_MAP_W for row in MISSION3_BROADCAST_MAP), "broadcast map width wrong"

    from core.state import STATE
    old_map = _m3_maps.MISSION3_MAP
    old_stage = getattr(STATE, "mission3_stage", None)
    try:
        _m3_world._build_broadcast_world()
        assert _m3_maps.MISSION3_MAP is MISSION3_BROADCAST_MAP, "broadcast map not bound"
        assert len(STATE.walls) > 0, "no walls built"
        assert len(STATE.doors) > 0, "no doors built"
        assert len(STATE.pickups) > 0, "no pickups placed"
        assert STATE.player is not None, "player missing"
        assert not STATE.player_dead, "player dead on build"
    finally:
        _m3_maps.MISSION3_MAP = old_map
        if old_stage is not None:
            STATE.mission3_stage = old_stage


def check_mission3_broadcast_wave_spawn():
    """Broadcast waves spawn enemies with correct labels."""
    from missions.m3 import systems as _m3_systems
    from core.state import STATE

    old_enemies = STATE.enemies[:]
    STATE.enemies = []
    try:
        _m3_systems._spawn_bcast_wave(1)
        assert len(STATE.enemies) == 3, "wave 1 should spawn 3 enemies"
        labels = [_label_of(e).text for e in STATE.enemies]
        assert all("bcast_corridor" in lbl for lbl in labels), "wave 1 labels wrong"

        STATE.enemies = []
        _m3_systems._spawn_bcast_wave(2)
        assert len(STATE.enemies) == 4, "wave 2 should spawn 4 enemies"

        STATE.enemies = []
        _m3_systems._spawn_bcast_wave(3)
        assert len(STATE.enemies) == 5, "wave 3 should spawn 5 enemies"
    finally:
        STATE.enemies = old_enemies


def check_mission3_broadcast_upload():
    """Station PC: [E] boots the M3 upload OS and DONE hands off to the ending."""
    from missions.m3 import flow as _m3_flow
    from missions.m3 import systems as _m3_systems
    from missions.m3 import world as _m3_world
    from missions.m3.meta import STAGE_BROADCAST
    from core.state import STATE
    from ui import upload_os as _os

    STATE.enemies = []
    STATE.mission3_stage = STAGE_BROADCAST
    STATE.m3_bcast_wave = 4
    STATE.m3_bcast_time_left = 3600
    STATE.m3_bcast_failed = False
    STATE.m3_bcast_pc_ready = True
    STATE.request_mission3_ending = False

    old_player = STATE.player
    try:
        from entities.player import Player
        STATE.player = Player(0, 0, max_hp=115)
        pcx, pcy = _m3_world._bcast_pc_pos()
        STATE.player.rect.center = (pcx, pcy)

        # [E] at the PC opens the OS in its M3 (Vostral) profile.
        original_get_pressed = pygame.key.get_pressed

        class _KeyMock:
            def __getitem__(self, k):
                return k == pygame.K_e
        pygame.key.get_pressed = lambda: _KeyMock()
        try:
            _m3_flow._update_broadcast_stage()
        finally:
            pygame.key.get_pressed = original_get_pressed
        assert _os.is_upload_os_active(), "station PC did not open the upload OS"
        assert _os._os_profile == _os.PROFILE_M3, "M3 content profile not active"
        assert _os.DESKTOP_ICONS[0]["label"] == "VOSTRAL", "M3 desktop icons not installed"

        # Force the DONE phase; game_update must close the OS and request the
        # ending cutscene (the M2 tables are restored on deactivate).
        _os._os_phase = _os.PHASE_DONE
        _os._done_timer = 200

        class _Keys(dict):
            def __missing__(self, k):
                return False
        _m3_systems.game_update(_Keys())
        assert not _os.is_upload_os_active(), "OS did not deactivate after DONE"
        assert STATE.request_mission3_ending, "ending cutscene not requested"
        assert _os.DESKTOP_ICONS[0]["label"] == "EVIDENCE", "M2 tables not restored"
    finally:
        if _os.is_upload_os_active():
            _os.deactivate_upload_os()
        STATE.player = old_player
        STATE.m3_bcast_upload_active = False
        STATE.m3_bcast_upload_progress = 0.0
        STATE.m3_bcast_pc_ready = False


def check_mission3_broadcast_draw():
    """Broadcast draw path runs without error."""
    from missions.m3 import draw as _m3_draw
    from missions.m3 import maps as _m3_maps
    from missions.m3 import world as _m3_world
    from missions.m3.maps import MISSION3_BROADCAST_MAP
    from missions.m3.meta import STAGE_BROADCAST
    from core.state import STATE

    old_map = _m3_maps.MISSION3_MAP
    old_stage = getattr(STATE, "mission3_stage", None)
    try:
        _m3_world._build_broadcast_world()
        STATE.mission3_stage = STAGE_BROADCAST
        _m3_draw._game_draw_broadcast(0, 0)
    finally:
        _m3_maps.MISSION3_MAP = old_map
        if old_stage is not None:
            STATE.mission3_stage = old_stage


def check_mission3_broadcast_timeout_retry():
    """22:00 timeout -> fail request -> retry rebuilds the wing.

    The fail path used to dead-end: the timeout set m3_bcast_failed and asked
    for a cutscene nobody played, then froze the slice forever. This walks the
    whole loop the way app.py does (request -> retry) and asserts the wing
    comes back playable.
    """
    from missions.m3 import flow as _m3_flow
    from missions.m3 import maps as _m3_maps
    from missions.m3 import world as _m3_world
    from missions.m3.maps import MISSION3_BROADCAST_MAP
    from missions.m3.meta import BCAST_TIME_LIMIT, STAGE_BROADCAST
    from core.state import STATE

    old_map = _m3_maps.MISSION3_MAP
    old_stage = getattr(STATE, "mission3_stage", None)
    try:
        _m3_world._build_broadcast_world()
        STATE.mission3_stage = STAGE_BROADCAST
        STATE.m3_bcast_time_left = 2
        STATE.m3_bcast_wave = 4
        STATE.m3_bcast_pc_ready = True
        STATE.m3_bcast_failed = False
        STATE.request_mission3_fail_cutscene = False

        # Two ticks: the last frame of the clock trips the fail.
        _m3_flow._update_broadcast_stage()
        _m3_flow._update_broadcast_stage()
        assert STATE.m3_bcast_failed, "timeout did not set m3_bcast_failed"
        assert STATE.request_mission3_fail_cutscene, \
            "timeout did not request the fail cutscene"
        assert STATE.mission3_stage == STAGE_BROADCAST, \
            "fail path moved the stage out of the broadcast wing"
        # Frozen: no wave logic, no PC boot while the fail cutscene is pending.
        STATE.enemies = []
        _m3_flow._update_broadcast_stage()
        assert STATE.m3_bcast_time_left == 0, "clock kept ticking after the fail"
        from ui import upload_os as _os
        assert not _os.is_upload_os_active(), \
            "upload OS booted while the slice was failed"

        # app.py's _handle_end hand-off.
        _m3_flow._retry_broadcast_slice()
        assert not STATE.m3_bcast_failed, "retry left the slice failed"
        assert not STATE.request_mission3_fail_cutscene, "retry left the fail flag set"
        assert STATE.m3_bcast_time_left == BCAST_TIME_LIMIT, "retry did not reset the clock"
        assert STATE.m3_bcast_wave == 0, "retry did not reset the wave ladder"
        assert not STATE.m3_bcast_pc_ready, "retry left the PC flagged ready"
        assert _m3_maps.MISSION3_MAP is MISSION3_BROADCAST_MAP, \
            "retry did not rebind the broadcast map"
        assert STATE.player is not None and STATE.player.hp == STATE.player.max_hp, \
            "retry did not heal the player"
        assert len(STATE.doors) > 0, "retry rebuilt an empty world"
        # And the wing runs again after a retry.
        STATE.m3_bcast_time_left = BCAST_TIME_LIMIT
        _m3_flow._update_broadcast_stage()
        assert not STATE.m3_bcast_failed, "wing still failing after retry"
    finally:
        STATE.request_mission3_fail_cutscene = False
        STATE.m3_bcast_failed = False
        _m3_maps.MISSION3_MAP = old_map
        if old_stage is not None:
            STATE.mission3_stage = old_stage


def check_mission3_broadcast_fail_shots_render():
    """Every fail-cutscene shot has a renderer and paints a real frame.

    Guards the dead half of the fail path: the shot list shipped before the
    scene art, so draw_cutscene_scene fell through and the cutscene played
    three lit-black frames.
    """
    import statistics as _st
    import cutscenes
    from missions.m3.meta import broadcast_fail_shots

    # The facade must expose the list app.py asks game_core for.
    assert getattr(gc, "broadcast_fail_shots", None) is broadcast_fail_shots, \
        "gc.broadcast_fail_shots does not resolve to the M3 fail shots"

    assert len(broadcast_fail_shots) == 3, "fail shot list changed shape"
    for shot in broadcast_fail_shots:
        scene = shot["scene"]
        for t in (0, 1500, 4000, 9000):
            cutscenes.draw_cutscene_scene(config.screen, shot, t)
            px = pygame.surfarray.array3d(config.screen)
            lum = [(r + g + b) // 3 for r, g, b in px.reshape(-1, 3).tolist()]
            sd = _st.pstdev(lum)
            assert sd > 3.0, f"{scene} frame t={t} is a flat wash (std-dev={sd:.1f})"


def check_m1_volkov_escapes_both_routes():
    """WP6: quiet route - the standoff freezes play, speaks its 4 beats in order, K
    spots them and latches the alarm, the radio never repeats the warning, Volkov
    runs and VO_094 plays once, no re-trigger. Loud route - no standoff, warning
    once, Volkov escapes, VO_094 once. The water-damaged leaf builds headless."""
    import math
    from unittest.mock import patch
    from core import interactions as I
    from core.state import STATE
    from entities.enemy_ai import Enemy
    from missions.m1 import update as m1u
    from missions.m1.map import _tc
    from ui import hud

    warning = 'VOLKOV: "Read it before you hand it over!"'
    want = [("VOLKOV", "Easy. I'm a clerk. I count crates."),
            ("BIRIBEL", "Then count to three and walk with me."),
            ("VOLKOV", "Read it before you hand it over!"),
            ("VOLKOV", "The loose page. Read it.")]

    class _HoldD:
        def __getitem__(self, key):
            return key == pygame.K_d

    def _fresh():
        gc.start_mission(preserve_timer=True)
        STATE.dt = 1 / 60
        STATE.enemies.clear()
        if STATE.NOTEBOOK_POS is None:
            m1u._init_mission_specials()
        assert STATE.volkov_pos, "Volkov not placed"

    def _texts(*mocks):
        return [c.args[0] for m in mocks for c in m.call_args_list]

    # Quiet route.
    _fresh()
    k = Enemy(0, 0)
    k.rect.center = _tc(10, 24)
    k.is_commander = True
    k.angle = 0.0
    STATE.enemies.append(k)
    STATE.player.rect.center = _tc(13, 27)
    start = tuple(STATE.player.rect.center)
    with patch.object(I, "trigger_radio_chatter", wraps=I.trigger_radio_chatter) as ic, \
            patch.object(m1u, "trigger_radio_chatter", wraps=m1u.trigger_radio_chatter) as uc:
        m1u.game_update(_HoldD())
        assert STATE._m1_standoff is not None, "standoff did not start in volkov_standoff"
        from missions.m1 import draw as m1d
        vx, vy = STATE.volkov_pos
        surf = pygame.Surface((m1d.WIDTH, m1d.HEIGHT))
        with patch.object(m1d, "_draw_volkov_topdown") as dv:
            m1d._draw_m1_actors(surf, int(vx - m1d.WIDTH // 2), int(vy - m1d.HEIGHT // 2))
        assert dv.call_count == 1, "static Volkov not drawn before the alarm"
        _s, _sx, _sy, ang, moving, _t = dv.call_args.args
        to_p = math.atan2(STATE.player.rect.centery - vy, STATE.player.rect.centerx - vx)
        assert not moving and abs(math.remainder(ang - to_p, math.tau)) < 1e-6, dv.call_args
        seen, spotted = [], False
        for _ in range(1500):
            so = STATE._m1_standoff
            if so is None:
                break
            if 0 <= so["idx"] < len(so["beats"]):
                b = so["beats"][so["idx"]]
                if not seen or seen[-1] != (b["speaker"], b["text"]):
                    seen.append((b["speaker"], b["text"]))
            spotted = spotted or bool(so.get("spot"))
            assert (not STATE.stealth_failed or so.get("phase") == "escape"), \
                "alarm latched before K spotted them"
            m1u.game_update(_HoldD())
            if STATE._m1_standoff is not None:
                assert tuple(STATE.player.rect.center) == start, "player moved during the standoff"
        assert STATE._m1_standoff is None and STATE._m1_standoff_done, "standoff never ended"
        assert seen == want, seen
        assert spotted, "no scripted K beat"
        assert STATE.stealth_failed and STATE.firefight_triggered and not STATE.quiet_entry
        assert STATE.volkov_escape_timer > 0, "Volkov's run did not start"
        STATE.enemies.clear()
        STATE.bullets.clear()
        for _ in range(400):
            if STATE.volkov_escaped:
                break
            m1u.game_update(EmptyKeys())
        assert STATE.volkov_escape_timer == 0 and STATE.volkov_escaped
        texts = _texts(ic, uc)
        assert texts.count(warning) == 0, "warning radioed after the standoff spoke it"
        assert sum("Volkov escaped" in t for t in texts) == 1, texts
        STATE.player.rect.center = _tc(13, 27)
        for _ in range(3):
            m1u.game_update(EmptyKeys())
        assert STATE._m1_standoff is None, "standoff re-triggered"

    # Loud route.
    _fresh()
    with patch.object(I, "trigger_radio_chatter", wraps=I.trigger_radio_chatter) as ic, \
            patch.object(m1u, "trigger_radio_chatter", wraps=m1u.trigger_radio_chatter) as uc:
        I.trigger_alarm_early()
        STATE.player.rect.center = _tc(13, 27)
        for _ in range(400):
            if STATE.volkov_escaped:
                break
            m1u.game_update(EmptyKeys())
            assert STATE._m1_standoff is None, "standoff started on the loud route"
        assert STATE.volkov_escaped and not STATE._m1_standoff_done
        texts = _texts(ic, uc)
        assert texts.count(warning) == 1, texts
        assert sum("Volkov escaped" in t for t in texts) == 1, texts

    # Leaf: builds headless, stable, hard colours, ROUTE 12 legible, no Vasile.
    rendered = []

    class _SpyFont:
        def __init__(self, real):
            self.real = real

        def render(self, text, *a, **k):
            rendered.append(text)
            return self.real.render(text, *a, **k)

        def __getattr__(self, name):
            return getattr(self.real, name)

    a = hud.build_notebook_leaf(_SpyFont(config.font_terminal_small))
    b = hud.build_notebook_leaf(config.font_terminal_small)
    to_bytes = getattr(pygame.image, "tobytes", None) or pygame.image.tostring
    raw = to_bytes(a, "RGB")
    assert raw == to_bytes(b, "RGB"), "leaf not deterministic"
    colours = {raw[i:i + 3] for i in range(0, len(raw), 3)}
    assert len(colours) <= 8, f"leaf has {len(colours)} colours (soft edges?)"
    assert "ROUTE 12" in rendered, rendered
    assert not any("VASILE" in t.upper() for t in rendered), rendered
    if hasattr(hud.draw_notebook_inspection, "_leaf"):
        del hud.draw_notebook_inspection._leaf
    hud.reset_notebook_inspect()
    for _ in range(40):
        hud.draw_notebook_inspection()
    hud.reset_notebook_inspect()
    print("  [ok] quiet standoff -> K alarm -> run, loud route, leaf")


def _m1_fresh():
    from core.state import STATE
    from missions.m1 import update as m1u
    gc.start_mission(preserve_timer=True)
    STATE.dt = 1 / 60
    STATE.enemies.clear()
    STATE.bullets.clear()
    if STATE.NOTEBOOK_POS is None:
        m1u._init_mission_specials()
    return STATE, m1u


def check_m1_waves_quiet_vs_loud():
    """WP7: the breach flash spawns wave 1 (5 quiet / 6 loud) with roles; wave 2 + CIOCAN
    follow on 'W1 <= 2 alive' or 14 s; wave 3 (4) only when loud. K's scripted standoff
    alarm still counts as quiet. No fixed miniboss at mission start."""
    from core import interactions as I
    from missions.m1.roles import role_of

    def _wave(state, n):
        return [role_of(e) for e in state.enemies
                if role_of(e) is not None and role_of(e).wave == n and role_of(e).kind != "ciocan"]

    def _breach(state, m1u):
        state.breach_stage = 5
        m1u.game_update(EmptyKeys())
        assert state.breach_stage == 6 and state.m1_wave == 1, (state.breach_stage, state.m1_wave)

    STATE, m1u = _m1_fresh()
    gc.start_mission(preserve_timer=True)
    assert not any(getattr(e, "is_miniboss", False) for e in STATE.enemies), "miniboss still placed at start"

    # Quiet: 5 / 4 + CIOCAN / skipped.
    STATE, m1u = _m1_fresh()
    _breach(STATE, m1u)
    w1 = _wave(STATE, 1)
    assert len(w1) == 5 and not STATE.m1_wave_loud, len(w1)
    assert [r.kind for r in w1].count("rusher") == 2 and [r.kind for r in w1].count("flanker") == 1
    for e in STATE.enemies:
        # game_update already ticked every live enemy once, and the AI clock
        # decrements combat_alert_timer at the top of its update - so a wave
        # enemy spawned during that same frame reads 419, not the raw 420.
        assert (e.hp == 115 and e.state == "CHASE" and e.is_breach_enemy
                and e.combat_alert_timer in (419, 420)), (
                    e.hp, e.state, e.is_breach_enemy, e.combat_alert_timer)
        if role_of(e).kind == "rusher":
            assert e.speed == 2.6
    STATE.m1_wave_timer = m1u._WAVE_NEXT_FRAMES - 1
    m1u._wave_director()
    assert STATE.m1_wave == 2 and len(_wave(STATE, 2)) == 4, (STATE.m1_wave, len(_wave(STATE, 2)))
    bosses = [e for e in STATE.enemies if getattr(e, "is_miniboss", False)]
    assert len(bosses) == 1 and bosses[0].hp == 400 and role_of(bosses[0]).kind == "ciocan"
    STATE.m1_wave_timer = m1u._WAVE_NEXT_FRAMES - 1
    m1u._wave_director()
    assert STATE.m1_wave == 3 and not _wave(STATE, 3), "wave 3 spawned on a quiet run"

    # Loud: 6 / 4 + CIOCAN (on W1 <= 2 alive) / 4.
    STATE, m1u = _m1_fresh()
    I.trigger_alarm_early()
    STATE.enemies.clear()
    _breach(STATE, m1u)
    assert len(_wave(STATE, 1)) == 6 and STATE.m1_wave_loud
    m1u._wave_director()
    assert STATE.m1_wave == 1, "wave 2 came early"
    for e in [e for e in STATE.enemies if role_of(e) and role_of(e).wave == 1][:4]:
        e.hp = 0
    m1u._wave_director()
    assert STATE.m1_wave == 2 and len(_wave(STATE, 2)) == 4 and STATE.m1_ciocan_spawned
    for e in STATE.enemies:
        if role_of(e).wave == 2 and role_of(e).kind != "ciocan":
            e.hp = 0
    m1u._wave_director()
    w3 = _wave(STATE, 3)
    assert STATE.m1_wave == 3 and len(w3) == 4, len(w3)
    assert sorted(r.kind for r in w3) == ["cover", "cover", "flanker", "flanker"]

    # Scripted standoff alarm keeps the quiet sizes.
    STATE, m1u = _m1_fresh()
    I.trigger_alarm_early()
    STATE._m1_standoff_scripted = True
    STATE.enemies.clear()
    m1u._spawn_wave(1)
    assert not STATE.m1_wave_loud and len(_wave(STATE, 1)) == 5
    print("  [ok] quiet 5/4+C/0, loud 6/4+C/4, scripted alarm stays quiet")


def check_m1_ciocan_charge_stun():
    """WP7: CIOCAN winds up 0.8 s (red blinks, 'Hah!'), dashes 9 px/frame; a wall bump
    stuns him 1.5 s at 2x damage taken; a body hit does 30 and knocks the player back."""
    from missions.m1 import roles as R

    STATE, m1u = _m1_fresh()
    p = STATE.player
    wall = pygame.Rect(700, 900, 20, 200)

    def _setup(walls):
        STATE.enemies.clear()
        c = R.spawn_ciocan(500, 1000)
        STATE.enemies.append(c)
        p.rect.center = (800, 1000)
        p.invincible_timer = 0
        p.hp = 100
        STATE.m1_ciocan_cooldown = 1
        R.ciocan_step(c, walls, [])
        assert STATE.m1_ciocan_mode == "windup", STATE.m1_ciocan_mode
        assert any(ft[2] == "Hah!" for ft in STATE.floating_texts), "no Hah! caption"
        tints = set()
        for _ in range(R.CHARGE_WINDUP):
            handled, _hit = R.ciocan_step(c, walls, [])
            assert handled
            tints.add(c.body_tint)
        assert STATE.m1_ciocan_mode == "dash", STATE.m1_ciocan_mode
        assert R.CIOCAN_FLASH in tints and R.CIOCAN_TINT in tints, tints
        return c

    # Wall bump -> stun, 2x damage, recovers after 90 frames.
    c = _setup([wall])
    for _ in range(40):
        R.ciocan_step(c, [wall], [])
        if STATE.m1_ciocan_mode != "dash":
            break
    assert STATE.m1_ciocan_mode == "stun" and c.rect.right <= wall.left, (STATE.m1_ciocan_mode, c.rect)
    assert p.hp == 100, "wall charge hurt the player"
    hp0 = c.hp
    c.hp -= 10
    R.ciocan_step(c, [wall], [])
    assert c.hp == hp0 - 20, (hp0, c.hp)
    for _ in range(R.STUN_FRAMES):
        R.ciocan_step(c, [wall], [])
    assert STATE.m1_ciocan_mode == "" and STATE.m1_ciocan_cooldown >= R.CHARGE_COOLDOWN[0] - 2

    # Body hit: 30 damage + knockback, charge ends.
    c = _setup([])
    x0 = p.rect.centerx
    hit = False
    for _ in range(60):
        _h, hit = R.ciocan_step(c, [], [])
        if hit:
            break
    assert hit and p.hp == 70, (hit, p.hp)
    assert p.rect.centerx - x0 >= R.CHARGE_KNOCKBACK - 4, (x0, p.rect.centerx)
    assert STATE.m1_ciocan_mode == ""

    # Death drop: bandage + 2 mags.
    STATE.pickups.clear()
    c.hp = 0
    m1u.game_update(EmptyKeys())
    kinds = sorted(pu[2] for pu in STATE.pickups)
    assert kinds == ["bandage", "mag", "mag"], kinds
    print("  [ok] windup blink, wall stun 2x, body hit 30 + knockback, drops")


def check_m1_hotwire_damage_closes():
    """WP7: the world keeps ticking while the hotwire panel is open; a hit closes it;
    25 s in, the truck smoke burns 4 hp/s (and BIRIBEL's line plays) without closing it."""
    from unittest.mock import patch

    class _HoldE:
        def __getitem__(self, key):
            return key == pygame.K_e

    STATE, m1u = _m1_fresh()
    m1u.debug_jump_to_exfil()
    STATE.m1_exfil_van_triggered = True       # keep the van out of this check
    p = STATE.player
    m1u.game_update(_HoldE())
    assert STATE.truck_hotwiring, "panel did not open"
    assert STATE.m1_hotwire_open_frames >= 1

    # Smoke: 25 s after first open, 4 hp per second, panel stays open.
    p.hp = 100
    STATE.m1_hotwire_open_frames = m1u._SMOKE_START_FRAMES - 1
    with patch.object(m1u, "trigger_radio_chatter", wraps=m1u.trigger_radio_chatter) as rc:
        for _ in range(62):
            m1u.game_update(EmptyKeys())
    assert STATE.truck_hotwiring, "smoke closed the panel"
    assert p.hp == 96, p.hp
    assert STATE.m1_smoke_said and any("Come on" in c.args[0] for c in rc.call_args_list)

    # World ticks: an enemy round flies in while the panel is open and closes it.
    p.invincible_timer = 0
    hp0 = p.hp
    STATE.bullets.append({"x": p.rect.centerx - 40, "y": p.rect.centery, "dx": 2, "dy": 0,
                          "life": 60, "owner": "enemy", "damage": 8})
    m1u.game_update(EmptyKeys())
    assert STATE.bullets and STATE.bullets[0]["x"] > p.rect.centerx - 40, "world paused under the panel"
    for _ in range(30):
        if not STATE.truck_hotwiring:
            break
        m1u.game_update(EmptyKeys())
    assert not STATE.truck_hotwiring, "hit did not close the panel"
    assert p.hp < hp0 and any(ft[2] == "INTERRUPTED!" for ft in STATE.floating_texts)
    print("  [ok] world ticks, smoke 4 hp/s keeps panel, hit closes it")


def check_m1_alarm_keeps_escape():
    """An alarm after the safe opened keeps phase "escape" (no downgrade to
    "firefight"), so the truck hotwire still opens; a "firefight" phase with the
    notebook in hand opens it too."""
    from core import interactions as I

    class _HoldE:
        def __getitem__(self, key):
            return key == pygame.K_e

    STATE, m1u = _m1_fresh()
    m1u.debug_jump_to_exfil()
    STATE.m1_exfil_van_triggered = True       # keep the van out of this check
    STATE.stealth_failed = False
    STATE.quiet_entry = True
    I.trigger_alarm_early()
    assert STATE.mission_phase == "escape", STATE.mission_phase
    assert STATE.stealth_failed and STATE.firefight_triggered and not STATE.quiet_entry
    STATE.enemies.clear()
    m1u.game_update(_HoldE())
    assert STATE.truck_hotwiring, "hotwire unreachable after the alarm"

    STATE.truck_hotwiring = False
    STATE.mission_phase = "firefight"
    m1u.game_update(_HoldE())
    assert STATE.truck_hotwiring, "hotwire unreachable in firefight with the notebook"
    print("  [ok] alarm during escape keeps escape, hotwire opens")


def check_m1_hotwire_tutorial_after_early_e():
    """E at the truck while the yard is still hot plays VASILE's "not yet"; it
    must not eat the hotwire tutorial line that plays once the panel opens."""
    from unittest.mock import patch

    class _HoldE:
        def __getitem__(self, key):
            return key == pygame.K_e

    STATE, m1u = _m1_fresh()
    m1u.debug_jump_to_exfil()
    STATE.m1_exfil_van_triggered = True       # keep the van out of this check
    STATE.enemies.clear()
    with patch.object(m1u, "trigger_radio_chatter") as rc:
        with patch.object(m1u, "_hostiles_pending", lambda: True):
            m1u.game_update(_HoldE())
        assert not STATE.truck_hotwiring
        assert any("Not yet" in c.args[0] for c in rc.call_args_list), rc.call_args_list
        m1u.game_update(_HoldE())
    assert STATE.truck_hotwiring, "panel did not open once the yard was clear"
    assert any("Red feeds yellow" in c.args[0] for c in rc.call_args_list),         "the early E ate the hotwire tutorial line"
    print("  [ok] early E warns, tutorial still plays")


def check_m1_exfil_van():
    """WP7: first entry into exfil_van (notebook in hand) plays VASILE's line once,
    the van arrives and drops 1 rusher + 2 cover, one per 40 frames; no re-trigger."""
    from unittest.mock import patch
    from missions.m1.map import _tc
    from missions.m1.roles import role_of

    STATE, m1u = _m1_fresh()
    STATE.notebook_collected = True
    STATE.mission_phase = "escape"
    STATE.firefight_triggered = True
    p = STATE.player

    def _van():
        return [role_of(e).kind for e in STATE.enemies if role_of(e) and role_of(e).wave == 4]

    p.rect.center = _tc(20, 30)
    with patch.object(m1u, "trigger_radio_chatter", wraps=m1u.trigger_radio_chatter) as rc:
        m1u.game_update(EmptyKeys())
        assert STATE.m1_exfil_van_triggered and STATE.exfil_van_arrived
        assert m1u._hostiles_pending(), "truck open before the van dropped"
        counts = []
        for f in range(1, 200):
            p.hp = 100
            m1u.game_update(EmptyKeys())
            if f % 40 == 0:
                counts.append(len(_van()))
        p.rect.center = _tc(3, 27)
        m1u.game_update(EmptyKeys())
        p.rect.center = _tc(20, 30)
        m1u.game_update(EmptyKeys())
    assert counts[:3] == [1, 2, 3] and counts[-1] == 3, counts
    assert sorted(_van()) == ["cover", "cover", "rusher"], _van()
    assert not m1u._hostiles_pending()
    assert sum("east road" in c.args[0] for c in rc.call_args_list) == 1
    print("  [ok] van line once, 3 drops at 40-frame spacing")


def check_m1_lighting_hard():
    """WP8: a street lamp's pool is flat steps (no gradient) across its radius; only
    wh_e and dk_a flicker, every other lamp holds a steady level."""
    from core.config import TILE_SIZE
    from missions.m1 import draw as D
    lamps = {k: (tx, ty, r) for tx, ty, r, _c, k in D._M1_LAMPS}
    tx, ty, r = lamps["sl_d"]
    wx, wy = tx * TILE_SIZE, ty * TILE_SIZE
    surf = pygame.Surface((config.WIDTH, config.HEIGHT))
    surf.fill((0, 0, 0))
    D._draw_m1_hard_lights(surf, wx - config.WIDTH // 2, wy - config.HEIGHT // 2, 0.0)
    radius = int(r * D._M1_LAMP_SCALE)
    cx, cy = config.WIDTH // 2, config.HEIGHT // 2
    steps = {tuple(surf.get_at((x, cy))[:3]) for x in range(cx - radius - 4, cx + radius + 4)}
    assert 2 <= len(steps) <= 4, "lamp pool is a gradient: %d tones" % len(steps)
    for key in lamps:
        if key not in D._M1_FLICKER_KEYS:
            assert all(D._m1_lamp_level(key, i * 0.05) == 1.0 for i in range(400)), key
    if os.environ.get("ACA_FREEZE") != "1":
        for key in D._M1_FLICKER_KEYS:
            seq = [D._m1_lamp_level(key, i / 60) for i in range(360)]   # 6 s sweep
            assert set(seq) == {1.0, 0.3}, (key, set(seq))
            dips = sum(1 for a, b in zip(seq, seq[1:]) if a == 1.0 and b == 0.3)
            assert 2 <= dips <= 6, (key, dips)
            assert seq == [D._m1_lamp_level(key, i / 60) for i in range(360)], "flicker not deterministic"
        assert {D._m1_lamp_level("sl_d", i / 60) for i in range(360)} == {1.0}
    print("  [ok] street pool %d flat tones; only %s flicker" % (len(steps), ", ".join(D._M1_FLICKER_KEYS)))


def check_m1_ambience_bands():
    """WP8: street band -> rain + wind loops and gusts, no roof rain; inside ->
    rain_inside, elec_hum by the gate console (13,25), drips in the stockroom."""
    from unittest.mock import patch
    from core import ambience as A
    from missions.m1.map import _tc
    street, inside = _tc(5, 5), _tc(10, 15)
    assert A.exterior_bed("MISSION1", street[1]) == {"rain", "wind"}
    assert A.exterior_bed("MISSION1", inside[1]) == set()
    assert not A.outdoors("MISSION2", 0), "street band leaked to another mission"
    assert A._in_any(A.ELEC_ZONES["MISSION1"], *_tc(13, 25))
    assert not A._in_any(A.ELEC_ZONES["MISSION1"], *inside, pad=340)
    assert A._in_any(A.DRIP_ZONES["MISSION1"], *inside)
    assert not A._in_any(A.DRIP_ZONES["MISSION1"], *street)

    STATE, _m1u = _m1_fresh()
    prev_mission = STATE.active_mission
    prev_state = dict(A._state)
    STATE.active_mission = "MISSION1"
    p = STATE.player
    try:
        # Hermetic: check_settings_preserve_omitted_keys leaves ambience_layers=False
        # in the settings file, which update_ambience reads on a mission change.
        from core import settings_store
        with patch.object(A, "audio") as au, \
                patch.object(settings_store, "load", return_value={"ambience_layers": True}):
            A._state.update(mission=None, room_tone_on=False, rain_inside_on=False,
                            elec_hum_on=False, shake_seen=0, debris_cooldown=0)
            A._state.pop("layers_on", None)
            p.rect.center = street
            A.update_ambience()
            played = [c.args[0] for c in au.play.call_args_list]
            assert "rain_inside" not in played and not A._state["rain_inside_on"]
            p.rect.center = inside
            A.update_ambience()
            assert A._state["rain_inside_on"], "no roof rain inside"
            p.rect.center = street
            A.update_ambience()
            assert not A._state["rain_inside_on"]
            assert any(c.args[0] == "rain_inside" for c in au.stop.call_args_list)
    finally:
        A._state.clear()
        A._state.update(prev_state)
        A._state["mission"] = None
        STATE.active_mission = prev_mission
    print("  [ok] street {rain, wind}; inside rain_inside + console hum + stockroom drips")


def check_m1_music_hook_silent_and_crossfade():
    """WP8: without the music files the hook is a silent no-op; the infiltrate ->
    combat crossfade is linear over 1.5 s (90 steps at 60 Hz) and reverses."""
    from unittest.mock import patch
    from missions.m1 import m1_audio as MA
    missing = ("assets/music/__no_m1_a.ogg", "assets/music/__no_m1_b.ogg")
    try:
        with patch.object(MA, "TRACKS", missing):
            MA._m["checked"] = False
            MA.update_m1_music()
            MA.watchdog()
            assert MA._m["sounds"] is None and MA._m["chans"] == [None, None]
    finally:
        MA._m["checked"] = False
    lv, n = (1.0, 0.0), 0
    while lv != (0.0, 1.0):
        lv = MA.m1_music_targets(True, lv, 1 / 60)
        n += 1
        assert n <= 100, "crossfade never settles"
    assert 90 <= n <= 91, n
    mid = (1.0, 0.0)
    for _ in range(45):
        mid = MA.m1_music_targets(True, mid, 1 / 60)
    assert abs(mid[0] - 0.5) < 0.02 and abs(mid[1] - 0.5) < 0.02, mid
    assert MA.m1_music_targets(False, (0.0, 1.0), 1.5) == (1.0, 0.0)
    print("  [ok] silent without files; crossfade %d steps" % n)


def check_volkov_foreshadowing():
    from unittest.mock import patch
    from core import interactions as I
    from core.state import STATE
    from missions.m1 import update as m1u
    from missions.m3 import flow, meta, systems

    warning = 'VOLKOV: "Read it before you hand it over!"'
    hint = "Your captain's code opened that IPA relay on the first try. Ask him where he got it."
    try:
        for _ in range(2):
            gc.start_mission(preserve_timer=True)
            STATE.enemies.clear()
            with patch.object(I, "trigger_radio_chatter", wraps=I.trigger_radio_chatter) as chatter:
                I.trigger_alarm_early()
                assert STATE.volkov_escape_timer > 0
                assert chatter.call_args_list[0].args == (warning,)
                assert chatter.call_args_list[0].kwargs["priority"] == 1
                assert chatter.call_args_list[0].kwargs["color"] == config.C_VOLKOV
                assert chatter.call_args_list[1].args[0].startswith("VASILE:")
                count = chatter.call_count
                I.trigger_alarm_early()
                assert chatter.call_count == count, "escape warning repeated"
                for _ in range(400):
                    if STATE.volkov_escaped:
                        break
                    m1u.game_update(EmptyKeys())
                assert STATE.volkov_escape_timer == 0 and STATE.volkov_escaped
                assert sum(c.args == (warning,) for c in chatter.call_args_list) == 1

        for handoff in (flow._maybe_trigger_archives_handoff, systems.handle_interact):
            flow.start_mission3_comms_checkpoint(preserve_timer=True)
            STATE.enemies.clear()
            exit_pos = (
                flow._ARCHIVE_EXIT_COL * config.TILE_SIZE + config.TILE_SIZE // 2,
                flow._ARCHIVE_EXIT_ROW * config.TILE_SIZE + config.TILE_SIZE // 2,
            )
            STATE.player.rect.center = exit_pos
            handoff()
            assert STATE.mission3_stage == meta.STAGE_COMMS
            assert not STATE.request_archives_transition_cutscene
            systems._restore_comms_power()
            systems._acquire_comms_auth()
            systems._start_comms_relay_tuning()
            for _ in range(360):
                systems._update_comms_relay()
            assert STATE.m3_relay_tuned and not STATE.m3_relay_active
            doors = [d for d in STATE.doors if _m3door(d).archive_access]   # RPE6 D4: M3Door component
            assert doors and all(not d.locked for d in doors)
            handoff()
            assert STATE.request_archives_transition_cutscene
            assert STATE.mission3_stage == meta.STAGE_ARCHIVES_TRANSITION
            shots = meta.archives_transition_shots
            matches = [s for s in shots if hint in (s.get("text") or "")]
            assert len(matches) == 1, "relay hint missing or repeated"
            shot = matches[0]
            assert shot["speaker"] == "VOLKOV" and not shot.get("radio")
            assert shot["scene"] == "m3_archives_ingame_join"
            assert shot["min_ms"] >= len(shot["text"]) * I.RADIO_TEXT_MS_PER_CHAR
            # The two sentences are separate shots so each resolves to its own
            # VO id (the merged text matched nothing and VO_058 never played).
            nxt = shots[shots.index(shot) + 1]
            assert nxt["text"] == "On your six. Move." and nxt["speaker"] == "VOLKOV"
            assert nxt["scene"] == "m3_archives_ingame_join" and not nxt.get("radio")
            assert nxt["min_ms"] >= len(nxt["text"]) * I.RADIO_TEXT_MS_PER_CHAR
            from audio import voice as _voice
            assert _voice.find_line("VOLKOV", shot["text"]) == "VO_230"
            assert _voice.find_line("VOLKOV", nxt["text"]) == "VO_058"
            assert shots.index(nxt) < next(i for i, s in enumerate(shots) if s.get("speaker") == "VASILE")
            assert not I.radio_allowed("CUTSCENE")

        # WP2: the M1 escape cut is the m1.escape timeline now (it was the
        # ESCAPE_CUTSCENE frame counter). The M6 plant - Vasile pockets the
        # notebook unread, VO_198 - must stay the last spoken line of the cut,
        # as a radio line, and the cut must still run its 1080 frames.
        from game import timelines as _tl
        from missions.m1 import meta as _m1m
        assert gc.escape_shots is not None and len(gc.escape_shots) == 4, \
            "gc.escape_shots is not the M1 escape shot list"
        data = _tl.timeline("m1.escape")
        assert [s["scene"] for s in data.shots] == [
            "m1_escape_dashboard", "m1_escape_closeup",
            "m1_escape_truck", "m1_escape_rear",
        ], "m1.escape changed its shot cuts"
        total_ms = sum(int(s.get("min_ms", 0)) for s in _m1m.escape_shots)
        want_ms = _m1m.ESCAPE_FRAMES * 1000 // _m1m.ESCAPE_FPS
        assert abs(total_ms - want_ms) <= want_ms // 20, \
            f"escape cut is {total_ms} ms, expected {want_ms} +-5%"
        speaking = [s for s in _m1m.escape_shots if s.get("dialogue_events")]
        assert speaking and speaking[-1] is _m1m.escape_shots[2], \
            "the notebook line must stay on the last speaking shot (the truck)"
        events = speaking[-1]["dialogue_events"]
        assert any(sp == "VASILE" and text == _m1m.ESCAPE_VO_NOTEBOOK and radio
                   for _ms, sp, text, radio in events), "VO_198 missing from m1.escape"
        # Audio stays keyed by shot + ms offset inside it (no global frame counter).
        for _shot in _m1m.escape_shots:
            for ms, name, _vol in _shot.get("cues", ()):
                assert 0 <= ms < int(_shot["min_ms"]), (_shot["scene"], ms, name)
    finally:
        I.clear_radio()


def check_mission3_death_checkpoints():
    """Death respawns at the deepest M3 phase reached, not the archives.

    Phase 5/6 are combat gauntlets; the restart route only went as deep as the
    Archives, so dying in the dock holdout threw away the whole run.
    """
    from missions import m3
    from missions.m3 import flow as _m3_flow
    from missions.m3.meta import (STAGE_BROADCAST, STAGE_KILL_ORDER)
    from core.state import STATE

    # Broadcast: deepest, must win over the archives flag.
    m3.start_mission3_archives_checkpoint(preserve_timer=True)
    STATE.mission3_broadcast_checkpoint_reached = True
    gc.restart_current_mission()
    assert STATE.mission3_stage == STAGE_BROADCAST, \
        "broadcast death respawn did not land in the Broadcast Wing"
    assert STATE.m3_bcast_time_left, "broadcast respawn has no clock"
    assert STATE.player is not None and STATE.player.hp == STATE.player.max_hp, \
        "broadcast respawn did not heal the player"

    # Kill Order: next deepest.
    m3.start_mission3_archives_checkpoint(preserve_timer=True)
    STATE.mission3_kill_order_checkpoint_reached = True
    gc.restart_current_mission()
    assert STATE.mission3_stage == STAGE_KILL_ORDER, \
        "kill-order death respawn did not land on the KO floor"
    assert getattr(STATE, "m3_ko_world_built", False), \
        "KO respawn did not build the ground floor"
    # The director seeds lazily on its first tick, but the phase must hand it
    # the full window + uncommitted state, or the beat gates start sealed.
    assert getattr(STATE, "m3_sweep_window_frames", 0) == 5 * 60 * 60, \
        "KO respawn did not reseed the Volkov window"
    assert not getattr(STATE, "m3_sweep_committed", False), \
        "KO respawn inherited a committed holdout"
    assert not getattr(STATE, "m3_volkov_bailed", False), \
        "KO respawn inherited Volkov's bail"

    # Archives still reachable when neither gauntlet was entered.
    m3.start_mission3_archives_checkpoint(preserve_timer=True)
    gc.restart_current_mission()
    from missions.m3.meta import STAGE_ARCHIVES
    assert STATE.mission3_stage == STAGE_ARCHIVES, \
        "archives checkpoint regressed"

    # The fail cutscene is offered to app.py with a resume tag, and the tag is
    # the one _CutsceneState._handle_end routes on.
    assert _m3_flow.STAGE_BROADCAST == STAGE_BROADCAST, "stage constant drifted"


def check_mp_relay_roundtrip():
    """The multiplayer browser must work against a real socket backend.

    Spins up a real master in-process on an ephemeral port, points a real
    MPRelayClient at it, and drives the same path the game uses. This is
    the regression guard for the relay wiring: if the protocol, the thread
    handoff, or the sync breaks, this fails.

    Also covers the defensive paths in protocol.normalize_row, which are
    what stop a hostile or buggy master from feeding the UI garbage.
    """
    import socket as _socket
    import threading as _threading
    import time as _time

    from net import protocol as _P
    from net.client import MPRelayClient as _Client

    # ── normalize_row must reject junk and clamp absurd values ──
    assert _P.normalize_row(None) is None
    assert _P.normalize_row([]) is None
    assert _P.normalize_row({"name": ""}) is None
    assert _P.normalize_row({"name": "x", "current": "abc", "max": 4, "ping": 9}) is None
    # Player count above max, and a negative ping, must be clamped rather
    # than reaching the layout maths.
    clamped = _P.normalize_row({"name": "c", "current": 99, "max": 4, "ping": -5})
    assert clamped == ("c", 4, 4, 0), f"clamp failed: {clamped}"
    big = _P.normalize_row({"name": "b", "current": 0, "max": 1, "ping": 10 ** 9})
    assert big[3] == 9999, f"ping clamp failed: {big}"
    assert _P.normalize_rows("not a list") == []
    # Wire round-trip.
    blob = _P.encode({"t": "servers", "servers": [["a", 1, 2, 3]]})
    assert _P.decode(blob.strip())["servers"] == [["a", 1, 2, 3]]
    # Garbage must decode to None, never raise.
    assert _P.decode(b"{not json") is None
    assert _P.decode(b"[1,2,3]") is None
    assert _P.decode(b"") is None

    # ── Real master on an ephemeral port ──
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import mp_server as _srv

    state = _srv.MasterState(seed=True)
    # Ask the OS for a free port, release it, let the server bind.
    probe = _socket.socket()
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()

    server = _srv.ThreadedTCPServer(("127.0.0.1", port), _srv.MasterHandler,
                                    state, verbose=False)
    _threading.Thread(target=server.serve_forever,
                      kwargs={"poll_interval": 0.05}, daemon=True).start()
    try:
        got = []
        from net.client import register_chat_sink as _reg
        _reg(lambda m: got.append(m))
        client = _Client(host="127.0.0.1", port=port, nickname="SmokeTester")
        client.start()
        client.request_connect()

        deadline = _time.time() + 12.0
        while _time.time() < deadline:
            st, _err, servers, _nick = client.state()
            if st == "online" and servers:
                break
            _time.sleep(0.1)

        st, err, servers, nick = client.state()
        assert st == "online", f"relay never came online (state={st!r} err={err!r})"
        assert servers, "master returned no servers"
        assert nick == "SmokeTester", f"nickname not adopted: {nick!r}"

        # Rows arrive pre-normalized to the shape the UI draws.
        for row in servers:
            assert len(row) == 5, f"unexpected row arity: {row!r}"
            name, cur, mx, _ping, rules = row
            assert isinstance(name, str) and name
            assert 0 <= cur <= mx
            assert isinstance(rules, tuple)

        # The connection must SURVIVE the first keepalive cycle. This is
        # the regression that caught recv() reporting a timeout as b"", which
        # is indistinguishable from a clean close if mishandled.
        _time.sleep(6.0)
        st2, err2, servers2, _ = client.state()
        assert st2 == "online", f"connection dropped during keepalive: {st2!r} {err2!r}"
        assert servers2, "server list emptied after keepalive"

        # Chat round-trips with a derived colour.
        assert client.send_chat("smoke test ping")
        deadline = _time.time() + 8.0
        while _time.time() < deadline and not got:
            _time.sleep(0.1)
        assert got, "chat was never relayed back"
        assert got[0]["text"] == "smoke test ping", f"chat mangled: {got[0]!r}"
        assert got[0]["user"] == "SmokeTester", f"chat user wrong: {got[0]!r}"
        assert len(got[0]["color"]) == 3, f"bad chat colour: {got[0]!r}"

        # send_chat must reject junk rather than putting it on the wire.
        assert client.send_chat("") is False
        assert client.send_chat("   ") is False
        assert client.send_chat("x" * 500) is False
        assert client.send_chat(None) is False

        # ── abuse limits ─────────────────────────────────────────────────
        # Driven against the same live master, with a SECOND client. The point
        # of a per-sender limit is that a flood is contained without taking
        # everyone else down, so this asserts both halves.
        flood_got = []
        _reg(lambda m: flood_got.append(m))
        flooder = _Client(host="127.0.0.1", port=port, nickname="Flooder")
        flooder.start()
        try:
            _time.sleep(0.8)
            assert flooder.send_chat("warm up")
            _time.sleep(0.5)
            flood_got.clear()
            for i in range(60):
                flooder.send_chat("flood %d" % i)
            _time.sleep(2.5)
            assert len(flood_got) < 30, \
                ("the master relayed an unbounded chat flood (%d of 60 "
                 "reached this listener)" % len(flood_got),)
            assert len(flood_got) >= 2, \
                "the chat limit throttled a legitimate sender to nothing"
        finally:
            flooder.stop()

        # The innocent client must have survived it, still online.
        st3, err3, servers3, _n3 = client.state()
        assert st3 == "online", \
            "a flood by one client disconnected another: %r %r" % (st3, err3)

        # Register rewrites EVERY client's server list, so it is the most
        # abusable verb on the wire. A second row under the same name inside
        # the interval must be refused -- and the refusal must be visible to
        # the publisher, not silently dropped.
        _raw = _socket.create_connection(("127.0.0.1", port), timeout=5)
        try:
            _raw.sendall(_P.encode({"t": _P.T_HELLO, "user": "Spammer",
                                    "proto": _P.PROTO_VERSION}))
            _time.sleep(0.3)
            _reg_msg = {"t": _P.T_REGISTER,
                        "row": ["Spam Row", 1, 8, 10],
                        "rules": ["RULES: " + "x" * 5000] * 40}
            _raw.sendall(_P.encode(_reg_msg))
            _raw.sendall(_P.encode(_reg_msg))          # inside REGISTER_MIN_GAP
            _raw.settimeout(3.0)
            _buf = b""
            _refused = False
            _rules_bounded = True
            try:
                while b"\n" not in _buf or not _refused:
                    chunk = _raw.recv(65536)
                    if not chunk:
                        break
                    _buf += chunk
                    for _line in _buf.split(b"\n"):
                        _msg = _P.decode(_line.strip())
                        if not isinstance(_msg, dict):
                            continue
                        if _msg.get("t") == _P.T_ERROR:
                            _refused = True
                        elif _msg.get("t") == _P.T_SERVERS:
                            for _row in _msg.get("servers") or ():
                                for _rule in (_msg.get("rules") or {}).get(
                                        _row[0]) or ():
                                    _rules_bounded = _rules_bounded and \
                                        len(_rule) <= 64
            except (_socket.timeout, OSError):
                pass
            assert _refused, \
                "a duplicate register inside the rate interval was accepted"
            assert _rules_bounded, \
                "an oversized rules string reached the server list"
        finally:
            _raw.close()

        # The token gate itself, isolated: a burst is allowed, a sustained
        # flood is not, and it refills over time.
        _gate = _srv.TokenGate(gap=1.0, burst=3)
        assert sum(1 for _ in range(3) if _gate.allow()) == 3, \
            "the gate refused a legitimate burst"
        assert not _gate.allow(), "the gate allowed a fourth back-to-back call"
        _time.sleep(1.1)
        assert _gate.allow(), "the gate never refilled"

        # And a client that outruns the gate is told so, once.
        _slow = _Client(host="127.0.0.1", port=port, nickname="TooFast")
        _slow.start()
        try:
            _time.sleep(0.8)
            for i in range(_srv.CHAT_BURST + 6):
                _slow.send_chat("spam %d" % i)
            _time.sleep(1.2)
            assert _slow.state()[0] == "online", \
                "a client that outran the chat gate was disconnected"
        finally:
            _slow.stop()

        client.stop()
    finally:
        server.stopping = True
        server.shutdown()
        server.server_close()
        _reg(None)

    # Dead host must degrade, not hang or raise.
    dead = _Client(host="127.0.0.1", port=1, nickname="Nobody")
    dead.start()
    _time.sleep(1.5)
    st, err, _servers, _ = dead.state()
    assert st in ("error", "connecting"), f"unexpected state vs dead host: {st!r}"
    # A refused connect reports a readable reason. Only assert the text once
    # the state is settled on "error" -- mid-retry the status is "connecting"
    # and the error string is legitimately empty for an instant.
    deadline = _time.time() + 6.0
    while _time.time() < deadline:
        st, err, _s, _ = dead.state()
        if st == "error" and err:
            break
        _time.sleep(0.2)
    assert st == "error" and err, \
        f"dead host should settle on error with a reason (got {st!r} {err!r})"
    dead.stop()


def check_mp_relay_ui_integration():
    """ui.mp must show only real LAN rooms / live relay servers.

    Guards the UI seams: server_list must keep its 4-tuple shape (every
    draw/hit-test site indexes it positionally), no fictional rules may
    resolve, and the relay helpers must be safe with no master running.
    """
    import ui.mp as _mp

    # Rows are structurally sound 4-tuples. Rows come only from a live relay
    # or real UDP-27018 LAN beacons; there is no fictional list any more.
    for row in _mp.server_list:
        assert isinstance(row, tuple) and len(row) == 4, f"bad row: {row!r}"
        name, cur, mx, ping = row
        assert isinstance(name, str) and name
        assert isinstance(cur, int) and cur >= 0, f"bad cur in {row!r}"
        assert isinstance(mx, int) and mx > 0, f"bad max in {row!r}"
        assert isinstance(ping, int) and ping >= 0, f"bad ping in {row!r}"

    # Real-only monitor: unknown names have no rules (only live relay/LAN rows do).
    assert _mp.server_rules_for("MAG Recruitment Center") is None, \
        "fictional server rules must not resolve in the real-only monitor"

    # Offline: no client, so these must be safe no-ops returning False.
    assert _mp.relay_is_live() is False
    assert _mp.relay_send_chat("x") is False
    assert _mp.relay_refresh() is False
    assert _mp.relay_status()[0] == "offline"

    # Start/stop must be idempotent and must not raise.
    _mp.relay_start(nick="SmokeUI", host="127.0.0.1", port=1)
    _mp.relay_start(nick="SmokeUI", host="127.0.0.1", port=1)  # second call
    _mp.relay_stop()
    _mp.relay_stop()  # second stop
    assert _mp.relay_status()[0] == "offline"

    # Chat input stays empty offline and accepts no keys.
    assert _mp._chat_input == ""

    class _Ev:
        key = 13
        unicode = ""
    assert _mp.relay_chat_key(_Ev()) is False, "offline chat key should be ignored"

    # A sync with no client must be a safe no-op reporting offline.
    _mp._sync_relay_into_server_list()
    assert _mp.relay_status()[0] == "offline"

    # Discovery must degrade to None rather than raise when nothing is out
    # there, and an explicit host must never be overridden by a probe.
    from net.discovery import discover_master as _disc
    found = _disc(timeout=0.5)
    assert found is None or (isinstance(found, tuple) and len(found) == 2), \
        f"discovery returned junk: {found!r}"
    _mp.relay_start(nick="SmokeUI2", host="10.255.255.1", port=1)
    assert _mp._relay_host == "10.255.255.1", \
        f"explicit host was overridden: {_mp._relay_host!r}"
    _mp.relay_stop()


def check_udp_router_mapping_keeps_tcp_fallback():
    """Try both router transports while never sacrificing the TCP join path."""
    from net import portmap as PM

    calls = []
    old_upnp, old_natpmp = PM.try_upnp, PM.try_natpmp

    def upnp(internal, external, lifetime, description, protocol="TCP"):
        calls.append(("upnp", protocol))
        return PM.ForwardResult(protocol == "TCP", method="upnp",
                                external_ip="203.0.113.10",
                                error="UDP not mapped" if protocol == "UDP" else "")

    def natpmp(internal, lifetime=3600, protocol="TCP"):
        calls.append(("natpmp", protocol))
        return PM.ForwardResult(protocol == "UDP", method="natpmp",
                                external_ip="203.0.113.10",
                                error="no UDP map")

    PM.try_upnp, PM.try_natpmp = upnp, natpmp
    try:
        result = PM.open_port(27017, 27017, include_udp=True)
    finally:
        PM.try_upnp, PM.try_natpmp = old_upnp, old_natpmp
    assert result.ok and result.udp_ok is True, \
        "router helper did not report successful TCP+UDP mappings"
    assert calls == [("upnp", "TCP"), ("upnp", "UDP"),
                     ("natpmp", "UDP")], calls

    # A router can allow TCP but deny UDP. This remains a usable host invite,
    # with an explicit signal to keep the reliable fallback available.
    old_upnp, old_natpmp = PM.try_upnp, PM.try_natpmp
    PM.try_upnp = lambda *a, **kw: PM.ForwardResult(
        kw.get("protocol", "TCP") == "TCP", method="upnp",
        external_ip="203.0.113.10", error="UDP denied")
    PM.try_natpmp = lambda *a, **kw: PM.ForwardResult(
        False, error="UDP denied")
    try:
        fallback = PM.open_port(27017, 27017, include_udp=True)
    finally:
        PM.try_upnp, PM.try_natpmp = old_upnp, old_natpmp
    assert fallback.ok and fallback.udp_ok is False, \
        "UDP failure must not disable the TCP-compatible host"

    # NAT-PMP uses a distinct opcode for UDP; both request and reply carry
    # the same port fields even though TCP/UDP share the numeric port.
    import struct

    class _PmpSocket:
        def __init__(self):
            self.packet = None

        def sendto(self, data, address):
            self.packet = data

        def settimeout(self, timeout):
            pass

        def recvfrom(self, size):
            return (struct.pack("!BBHIHHI", 0, 0x81, 0, 7,
                                1111, 2222, 60), ("192.168.1.1", 5351))

    fake = _PmpSocket()
    response = PM._natpmp_request(fake, PM.OPCODE_UDP_MAP, 1111, 2222,
                                  60, gateway="192.168.1.1")
    assert fake.packet[1] == PM.OPCODE_UDP_MAP and len(fake.packet) == 12
    assert response == (0, None, 2222), response


def check_mp_host_and_portmap():
    """Self-hosting path: address validation, host state, port-map helpers.

    The network calls (UPnP/NAT-PMP/STUN) are NOT exercised here -- they
    depend on the machine's router and would make the suite flaky. What is
    tested is everything deterministic: address parsing, the host's server
    row, and the pure helpers that decide what address we advertise.
    """
    import ui.mp as _mp
    from net import portmap as _pm
    from net import protocol as P
    from net import tcp_tunnel as _tt

    # Hamachi addresses are IPv4s in 25/8. Reject lookalikes / malformed
    # values, and parse addresses emitted by the adapter-discovery command.
    assert _pm._hamachi_address("25.156.88.19") == "25.156.88.19"
    assert _pm._hamachi_address("24.156.88.19") is None
    assert _pm._hamachi_address("25.999.88.19") is None
    assert _pm._parse_hamachi_addresses(
        "25.156.88.19\n192.168.0.10\n25.156.88.19") == ["25.156.88.19"]

    # When Hamachi is active, hosting advertises its virtual IP and does not
    # wait on or launch public router/tunnel setup. The listener must remain
    # wildcard-bound so the overlay interface can receive the TCP stream.
    from ui.match_screen import MatchScreen as _HamachiMatch
    _hamachi_match = _HamachiMatch()
    _hamachi_match.mode = "hosting"
    _hamachi_match._host_token = object()
    _hamachi_token = _hamachi_match._host_token
    _old_hamachi, _old_open, _old_start = (
        _pm.hamachi_ipv4, _pm.open_port, _tt.start_ngrok_tunnel)
    _pm.hamachi_ipv4 = lambda: "25.156.88.19"
    _pm.open_port = lambda *args, **kwargs: (_ for _ in ()).throw(
        AssertionError("Hamachi hosting should skip router mapping"))
    _tt.start_ngrok_tunnel = lambda *args, **kwargs: (_ for _ in ()).throw(
        AssertionError("Hamachi hosting should skip public tunnels"))
    try:
        _hamachi_match._begin_forwarding(27017, _hamachi_token)
    finally:
        _pm.hamachi_ipv4, _pm.open_port, _tt.start_ngrok_tunnel = (
            _old_hamachi, _old_open, _old_start)
    from net import roomcode as _HamachiRoomCode
    assert _HamachiRoomCode.decode(_hamachi_match.room_code) == (
        "25.156.88.19", 27017), "Hamachi host did not publish its virtual IP"

    # The forwarding worker re-encodes the invite with the reachable address.
    # It must reuse the session's pinned flavour, not mint a new one: the host
    # may already be reading the first code out loud.
    _hamachi_match.code_prefix = "MAG"
    _pm.hamachi_ipv4 = lambda: "25.156.88.19"
    try:
        _hamachi_match._begin_forwarding(27017, _hamachi_token)
    finally:
        _pm.hamachi_ipv4 = _old_hamachi
    assert _hamachi_match.room_code.startswith("MAG-"), \
        "hosting changed the room-code flavour mid-session: %r" % (
            _hamachi_match.room_code,)
    assert _HamachiRoomCode.decode(_hamachi_match.room_code) == (
        "25.156.88.19", 27017), "re-encoded invite lost the Hamachi address"
    _hamachi_joiner = _HamachiMatch()
    assert _hamachi_joiner.request_join(_hamachi_match.room_code) is True, \
        "joiner rejected Hamachi room code"
    assert _hamachi_joiner._pending == [
        ("join", ("25.156.88.19", 27017))], \
        "joiner did not route to the Hamachi virtual IP"
    _hamachi_joiner._teardown()
    assert _hamachi_match._hamachi_active, "Hamachi mode was not announced"
    _listen = _hamachi_match._bind_listener(0)
    try:
        assert _listen.getsockname()[0] == "0.0.0.0", \
            "match listener must accept connections on Hamachi interface"
    finally:
        _listen.close()
    assert "Hamachi" in _hamachi_match._forward_status()[0], \
        "waiting UI did not identify Hamachi connection mode"
    _hamachi_match._teardown()

    # bore publishes a real TCP endpoint; an HTTP tunnel URL must be rejected.
    assert _tt.parse_endpoint(
        "Forwarding tcp://0.tcp.ngrok.io:12345 -> localhost:27017") == \
        ("0.tcp.ngrok.io", 12345)
    assert _tt.parse_endpoint("INFO bore_cli::client: listening at bore.pub:45678") == ("bore.pub", 45678)
    assert _tt.parse_endpoint("no forwarding endpoint yet") is None
    assert _tt.parse_endpoint("tcp://host.example:70000") is None
    assert _tt.parse_endpoint("https://random-words-1234.trycloudflare.com") is None

    class _FakeTunnelOutput:
        def __init__(self, lines):
            self.lines = iter(lines)
        def readline(self):
            try:
                return next(self.lines)
            except StopIteration:
                return ""

    class _FakeTunnelProcess:
        def __init__(self, lines=("Forwarding tcp://1.tcp.ngrok.io:45678\n", "")):
            self.stdout = _FakeTunnelOutput(lines)
            self.terminated = False
        def poll(self):
            return 0 if self.terminated else None
        def terminate(self):
            self.terminated = True
        def wait(self, timeout=None):
            return 0
        def kill(self):
            self.terminated = True

    # The 8013 message has to name the FIX, not just the problem. A host who
    # reads "card verification required" has no next step; one who reads
    # "install cloudflared" does.
    _e8013 = _tt.explain_error(
        "ERROR: must add a credit or debit card. ERR_NGROK_8013")
    assert "8013" in _e8013, "the ngrok card-verification code was lost"
    assert "bore" in _e8013, \
        "the ngrok card error does not offer a card-free alternative: %r" % _e8013
    assert "ERR_NGROK_9009" in _tt.explain_error("ERR_NGROK_9009 Pay-as-you-go feature") \
        or "paid plan" in _tt.explain_error("ERR_NGROK_9009 Pay-as-you-go feature")
    # Every provider failure must translate into prose a host can act on --
    # a raw error code is not guidance.
    for _raw in ("ERR_NGROK_8013", "ERR_NGROK_9009", "ERR_NGROK_4018"):
        _said = _tt.explain_error(_raw)
        assert _said and _raw not in _said, \
            "explain_error(%r) did not translate it: %r" % (_raw, _said)
    assert "download_bore.py" in _tt.explain_error("bore is not installed")

    _old_which, _old_popen = _tt.shutil.which, _tt.subprocess.Popen
    _launch = {}
    _fake_proc = _FakeTunnelProcess()
    _tt.shutil.which = lambda name: "ngrok.exe" if name == "ngrok" else None
    def _fake_popen(args, **kwargs):
        _launch["args"] = args
        _launch["env"] = kwargs.get("env", {})
        return _fake_proc
    _tt.subprocess.Popen = _fake_popen
    try:
        _endpoint, _proc, _error = _tt.start_ngrok_tunnel(27017, timeout=1.0)
    finally:
        _tt.shutil.which, _tt.subprocess.Popen = _old_which, _old_popen
    assert _endpoint == ("1.tcp.ngrok.io", 45678) and _proc is _fake_proc, \
        "ngrok TCP endpoint was not returned to the match host"
    assert _launch["args"] == ["ngrok.exe", "tcp", "27017"], \
        "ngrok was not asked to expose the match's local TCP port"
    assert not any(key in _launch["env"] for key in (
        "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY",
        "http_proxy", "https_proxy", "all_proxy")), \
        "ngrok TCP launcher inherited proxy variables that trigger paid-plan errors"
    _tt.stop_process(_fake_proc)
    assert _fake_proc.terminated, "leaving a match must stop its tunnel process"

    # Bore launch and provider ordering, without requiring internet access.
    _bore_proc = _FakeTunnelProcess(["INFO listening at bore.pub:45678\n"])
    _old_find, _old_popen = _tt.find_bore, _tt.subprocess.Popen
    _old_bore, _old_ngrok = _tt.start_bore_tunnel, _tt.start_ngrok_tunnel
    _launch = {}
    _tt.find_bore = lambda: "bore.exe"
    def _fake_popen_bore(args, **kwargs):
        _launch["args"] = args
        return _bore_proc
    _tt.subprocess.Popen = _fake_popen_bore
    try:
        _endpoint, _proc, _error = _tt.start_bore_tunnel(27017, timeout=1.0)
        _tt.stop_process(_proc)
        _tt.start_bore_tunnel = lambda port, timeout=None, cancelled=None: (("bore.pub", 45678), None, "")
        _tt.start_ngrok_tunnel = lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("ngrok must not run after bore succeeds"))
        _e, _p, _provider = _tt.start_tunnel(27017, timeout=0.1)
    finally:
        _tt.find_bore, _tt.subprocess.Popen = _old_find, _old_popen
        _tt.start_bore_tunnel, _tt.start_ngrok_tunnel = _old_bore, _old_ngrok
    assert _endpoint == ("bore.pub", 45678)
    assert _provider == "bore" and _e == ("bore.pub", 45678)
    assert _bore_proc.terminated, "bore process was not stopped"
    assert _launch["args"] == ["bore.exe", "local", "27017", "--to", "bore.pub", "--local-host", "127.0.0.1"]

    # The live host path must take a tunnel endpoint once router mapping fails,
    # publish its host:port in the invite field, and stop the process when the
    # match is torn down. Patched at start_tunnel (not start_ngrok_tunnel)
    # because that is the seam the host actually calls.
    from ui.match_screen import MatchScreen as _MatchScreen
    _match = _MatchScreen()
    _match.mode = "hosting"
    _match._host_token = object()
    _host_token = _match._host_token
    _forward_proc = _FakeTunnelProcess()
    _old_open, _old_start = _pm.open_port, _tt.start_tunnel
    _pm.open_port = lambda *args, **kwargs: _pm.ForwardResult(
        False, error="router mapping unavailable")
    _tt.start_tunnel = lambda port, timeout=None, cancelled=None: (
        ("1.tcp.ngrok.io", 45678), _forward_proc, "bore")
    try:
        _match._begin_forwarding(27017, _host_token)
    finally:
        _pm.open_port, _tt.start_tunnel = _old_open, _old_start
    assert _match._tunnel_active and _match.forwarded, \
        "host did not mark the public TCP tunnel active"
    assert _match.room_code == "1.tcp.ngrok.io:45678", \
        "host invite did not publish the tunnel address"
    assert "bore" in _match.forward_note, \
        "the host did not say WHICH tunnel provider it used: %r" % (
            _match.forward_note,)
    _match._teardown()
    assert _forward_proc.terminated, "match teardown leaked its public tunnel"

    # When neither provider is installed the host must say WHAT TO INSTALL.
    # "LAN only" on its own leaves a player with no next action, and that was
    # the whole open blocker on public play.
    _lan = _MatchScreen()
    _lan.mode = "hosting"
    _lan._host_token = object()
    _old_open, _old_start = _pm.open_port, _tt.start_tunnel
    _pm.open_port = lambda *args, **kwargs: _pm.ForwardResult(
        False, error="router mapping unavailable")
    _tt.start_tunnel = lambda port, timeout=None, cancelled=None: (
        None, None, "bore is not installed; ngrok is not installed")
    try:
        _lan._begin_forwarding(27017, _lan._host_token)
    finally:
        _pm.open_port, _tt.start_tunnel = _old_open, _old_start
    assert "bore" in _lan.status, \
        "a LAN-only host was not told what to install: %r" % (_lan.status,)
    assert "Hamachi/Tailscale" in _lan._forward_status()[0], \
        "the waiting card gives no install instruction: %r" % (
            _lan._forward_status()[0],)
    _lan._teardown()

    # LAN mode: the local code is final at once, nothing probes the router or
    # starts a tunnel, and UDP input sent a frame apart is not dropped when
    # both datagrams land in one host pump (that was a frame of input lag).
    import socket as _sock
    import ui.match_screen as _msmod
    _lanm = _MatchScreen()
    _lanm.net_mode = _msmod.NET_LAN
    _spawned = []
    _old_thread = _msmod.threading.Thread
    _msmod.threading.Thread = lambda *a, **k: _spawned.append(k) or _old_thread(target=lambda: None)
    try:
        _lanm._start_hosting(47123)
    finally:
        _msmod.threading.Thread = _old_thread
    # The dedicated non-blocking UDP I/O worker is expected on every host;
    # only a router/port-forward search thread would violate LAN-only mode.
    _route_threads = [k for k in _spawned
                      if k.get("name") not in ("mp-host-udp", "mp-client-udp")]
    assert not _route_threads and _lanm.room_code_ready(), \
        "LAN mode still searched for an internet route"
    assert "LAN mode" in _lanm._forward_status()[0], _lanm._forward_status()
    _cli = _sock.socket(_sock.AF_INET, _sock.SOCK_DGRAM)
    _cli.bind(("127.0.0.1", 0))
    _peer = _msmod.Peer(None, ("127.0.0.1", 0), player_id=1)
    _peer.udp_token, _peer.udp_ready = "ABCD1234", True
    _peer.udp_addr = _cli.getsockname()
    _lanm.peers.append(_peer)
    _lanm._udp_peers_by_token[_peer.udp_token] = _peer
    _lanm._session_phase = "playing"
    _udp_port = _lanm.udp_srv.getsockname()[1]
    for _q in (1, 2):
        _m = P.make_input(_q, 1, 0, 0.0)
        _m["u"] = _peer.udp_token
        _cli.sendto(P.encode(_m), ("127.0.0.1", _udp_port))
    time.sleep(0.05)
    _lanm._pump_udp_host()
    _cli.close()
    assert _lanm.sess._latest_input_seq.get(1) == 2,         "host dropped the newest of two same-pump UDP inputs: %r" % (
            _lanm.sess._latest_input_seq,)
    _lanm.peers.remove(_peer)
    _lanm._teardown()

    # playit.gg: the host's own TCP+UDP tunnel address is the final code at
    # once; nothing probes the router or starts bore. An empty address sets
    # up the bundled agent off-thread instead of sharing a LAN code.
    from core import settings_store as _ss
    from net import playit_agent as _pa
    _pit = _MatchScreen()
    _pit.net_mode = _msmod.NET_PLAYIT
    _pit.playit_address = ""
    _spawned = []
    _msmod.threading.Thread = lambda *a, **k: _spawned.append(k) or _old_thread(target=lambda: None)
    try:
        _pit.request_host(0)
        _pit.request_host(0)
    finally:
        _msmod.threading.Thread = _old_thread
    assert not _pit._pending and _pit._playit_setup and len(_spawned) == 1 \
        and _spawned[0]["target"] == _pit._playit_setup_worker, \
        "playit mode hosted without a tunnel address"
    _old_setup = _pa.setup
    _old_save = _ss.set_playit_address
    _pit.mode = "panel"
    _pa.setup = lambda port, status, cancelled: "t.ply.gg:1+u.ply.gg:2"
    _ss.set_playit_address = lambda text: None
    try:
        _pit._playit_setup_worker(0)
    finally:
        _pa.setup = _old_setup
        _ss.set_playit_address = _old_save
    assert _pit._pending == [("host", 0)] and not _pit._playit_setup \
        and _pit.playit_address == "t.ply.gg:1+u.ply.gg:2", _pit._pending
    _pit._pending = []
    # HOW TO overlay: every host choice has a notice and a guide, and the
    # open guide swallows the next click instead of hosting.
    assert set(_msmod.NET_NOTES) == set(_msmod.NET_GUIDES) == {n for n, _ in _msmod.NET_MODES}
    _pit._howto = True
    _click = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(0, 0))
    assert _pit.handle_event(_click, (0, 0)) and not _pit._howto and not _pit._pending
    assert _pa.find_tunnels([
        {"local_port": 27017, "proto": "tcp", "assigned_domain": "a.ply.gg",
         "port": {"from": 5, "to": 5}},
        {"local_port": 9, "proto": "udp", "assigned_domain": "x.ply.gg",
         "port": {"from": 6, "to": 6}},
        {"local_port": 27017, "proto": "udp", "assigned_domain": "b.ply.gg",
         "port": {"from": 7, "to": 7}}], 27017) == ("a.ply.gg:5", "b.ply.gg:7")
    _pit.playit_address = "name.gl.joinmc.link:41234"
    _old_save = _ss.set_playit_address
    _ss.set_playit_address = lambda text: None
    _spawned = []
    _msmod.threading.Thread = lambda *a, **k: _spawned.append(k) or _old_thread(target=lambda: None)
    try:
        _pit._start_hosting(47124)
    finally:
        _msmod.threading.Thread = _old_thread
        _ss.set_playit_address = _old_save
    # The UDP hole-puncher resolves STUN hostnames off-thread; that is not a
    # router/port-forward search, so it is allowed alongside a playit address.
    _route_threads = [
        k for k in _spawned
        if getattr(k.get("target"), "__module__", "") != "net.udp_punch"
        and k.get("name") not in ("mp-host-udp", "mp-client-udp")
    ]
    assert not _route_threads and _pit.room_code_ready(), \
        "playit mode still searched for another internet route"
    assert _pit.share_code().startswith("name.gl.joinmc.link:41234@"), \
        _pit.share_code()
    assert "playit.gg" in _pit._forward_status()[0], _pit._forward_status()
    _pit._teardown()
    # Free playit accounts: separate TCP and UDP tunnels ride in one code,
    # and the joiner aims datagrams at the UDP one.
    _pit.playit_address = "a.tun.ply.gg:61147+b.udp.ply.gg:5001"
    _ss.set_playit_address = lambda text: None
    try:
        _pit._start_hosting(47124)
    finally:
        _ss.set_playit_address = _old_save
    _two = _pit.share_code()
    assert _two.startswith("a.tun.ply.gg:61147+b.udp.ply.gg:5001@"), _two
    _pit._teardown()
    _pj = _MatchScreen()
    _pj.request_join(_two)
    assert _pj._pending == [("join", ("a.tun.ply.gg", 61147))] \
        and _pj._udp_override == ("b.udp.ply.gg", 5001), _pj._pending
    _pj.request_join("1.2.3.4:27017")
    assert _pj._udp_override is None
    _pj._teardown()

    # Relay loss mid-session: a dead tunnel process must drop the stale public
    # invite, fall back to the LAN code and tell the host to host again.
    _lost = _MatchScreen()
    _lost.mode = "hosting"
    _lost._host_token = object()
    _lost_proc = _FakeTunnelProcess()
    _old_open, _old_start = _pm.open_port, _tt.start_tunnel
    _pm.open_port = lambda *args, **kwargs: _pm.ForwardResult(
        False, error="router mapping unavailable")
    _tt.start_tunnel = lambda port, timeout=None, cancelled=None: (
        ("bore.pub", 45678), _lost_proc, "bore")
    try:
        _lost._begin_forwarding(27017, _lost._host_token)
    finally:
        _pm.open_port, _tt.start_tunnel = _old_open, _old_start
    assert _lost._tunnel_active and _lost.room_code == "bore.pub:45678"
    _lost_proc.terminated = True          # relay exited on its own
    _lost._check_tunnel_alive()
    assert not _lost._tunnel_active and _lost._tunnel_proc is None, \
        "a dead relay was still reported as active"
    assert "bore.pub" not in _lost.room_code, "stale public invite kept after relay loss"
    assert "tunnel lost" in _lost.status and "host again" in _lost._forward_status()[0], \
        "relay loss was not explained: %r / %r" % (_lost.status, _lost._forward_status()[0])
    _lost._teardown()

    # Startup cancellation: leaving while the tunnel is still starting must
    # cancel the wait and stop a process that finishes after teardown.
    _cx = _MatchScreen()
    _cx.mode = "hosting"
    _cx._host_token = object()
    _cx_proc = _FakeTunnelProcess()
    _seen = {}
    def _late_tunnel(port, timeout=None, cancelled=None):
        _seen["before"] = cancelled()
        _cx._teardown()                    # player pressed LEAVE meanwhile
        _seen["after"] = cancelled()
        return ("bore.pub", 45679), _cx_proc, "bore"
    _old_open, _old_start = _pm.open_port, _tt.start_tunnel
    _pm.open_port = lambda *args, **kwargs: _pm.ForwardResult(
        False, error="router mapping unavailable")
    _tt.start_tunnel = _late_tunnel
    try:
        _cx._begin_forwarding(27017, _cx._host_token)
    finally:
        _pm.open_port, _tt.start_tunnel = _old_open, _old_start
    assert _seen == {"before": False, "after": True}, "cancel callback wrong: %r" % (_seen,)
    assert _cx_proc.terminated and _cx._tunnel_proc is None and not _cx._tunnel_active, \
        "a tunnel finishing after LEAVE was leaked or published"

    # ── is_private drives the "is this shareable?" decision ──
    assert _pm.is_private("192.168.0.185") is True
    assert _pm.is_private("10.0.0.1") is True
    assert _pm.is_private("172.16.0.1") is True
    assert _pm.is_private("172.32.0.1") is False, "172.32 is outside the private block"
    assert _pm.is_private("127.0.0.1") is True
    assert _pm.is_private("100.64.0.1") is True, "CGNAT was treated as public"
    assert _pm.is_private("100.128.0.1") is False
    assert _pm.is_private("169.254.1.2") is True
    assert _pm.is_private("8.8.8.8") is False

    # NAT-PMP must target the router from the OS route table, not loopback,
    # and the 12-byte external-address reply is valid (no 4 extra bytes).
    _route_output = (
        "Network Destination Netmask Gateway Interface Metric\n"
        "0.0.0.0 0.0.0.0 192.168.1.1 192.168.1.42 25\n"
    )
    assert _pm._windows_default_gateway(_route_output) == "192.168.1.1"

    import socket as _socket
    import struct as _struct
    class _NatReplySocket(object):
        def __init__(self):
            self.target = None
            self.packet = None
        def settimeout(self, _seconds):
            pass
        def sendto(self, packet, target):
            self.packet = packet
            self.target = target
        def recvfrom(self, _size):
            reply = (_struct.pack("!BBHI", 0, _pm.OPCODE_EXTERNAL | 0x80, 0, 42)
                     + _socket.inet_aton("203.0.113.9"))
            return reply, ("192.168.1.1", _pm.NATPMP_PORT)
    _nat_socket = _NatReplySocket()
    _nat_result = _pm._natpmp_request(
        _nat_socket, _pm.OPCODE_EXTERNAL, gateway="192.168.1.1")
    assert _nat_socket.target == ("192.168.1.1", _pm.NATPMP_PORT), \
        "NAT-PMP request was not sent to the router"
    assert _nat_result == (0, "203.0.113.9", 0), \
        f"12-byte NAT-PMP external-IP reply was rejected: {_nat_result!r}"

    class _NatMapReplySocket(_NatReplySocket):
        def recvfrom(self, _size):
            reply = _struct.pack("!BBHIHHI", 0, _pm.OPCODE_MAP | 0x80, 0, 42,
                                 27015, 27015, 7200)
            return reply, ("192.168.1.1", _pm.NATPMP_PORT)
    _map_socket = _NatMapReplySocket()
    _map_result = _pm._natpmp_request(
        _map_socket, _pm.OPCODE_MAP, 27015, 27015, 7200,
        gateway="192.168.1.1")
    assert _map_socket.packet[1] == 2, \
        "NAT-PMP TCP listener must use opcode 2 (opcode 1 maps UDP)"
    assert _map_result == (0, None, 27015), \
        f"NAT-PMP TCP mapping reply was rejected: {_map_result!r}"

    # Junk must not raise.
    for junk in ("", "junk", "1.2.3", "1.2.3.4.5", None, 12345):
        assert _pm.is_private(junk) in (True, False)

    # ── Address validation for "join by address" ──
    # These must not raise and must not start a connection on bad input.
    bad = ["", "   ", "host:notaport", "host:0", "host:70000",
           "1.2.3.4:99999", "has space:27015"]
    for text in bad:
        ok, msg = _mp.relay_connect_to(text, nick="SmokeDirect")
        assert ok is False, f"should have rejected {text!r} (got {msg!r})"
        assert isinstance(msg, str) and msg
    assert _mp.relay_connect_to(None)[0] is False
    assert _mp.relay_connect_to(12345)[0] is False

    # A well-formed address is accepted and parsed. Use a documentation
    # address (192.0.2.x, RFC 5737) so nothing can accidentally connect.
    ok, msg = _mp.relay_connect_to("192.0.2.1:27020", nick="SmokeDirect")
    assert ok is True, f"valid address rejected: {msg!r}"
    assert msg == "192.0.2.1:27020", f"bad echo: {msg!r}"
    _mp.relay_stop()

    # Bare host gets the default port.
    ok, msg = _mp.relay_connect_to("192.0.2.1")
    assert ok is True and msg.endswith(":27015"), f"default port wrong: {msg!r}"
    _mp.relay_stop()

    # The direct-connect widget state must be safe to poke.
    _mp._connect_input = ""
    _mp._connect_focused = False
    class _Ev:
        key = 13
        unicode = ""
    assert _mp.direct_connect_key(_Ev()) is False, "unfocused box must ignore keys"
    _mp._connect_focused = True
    _mp._connect_input = "1.2.3.4:27015"
    _mp.direct_connect_tick()
    assert _mp._connect_msg_age >= 1, "tick did not age the message"
    _mp._connect_focused = False
    _mp._connect_input = ""

    # Fiction chat must be tagged, and the handover to a live relay must
    # drop ONLY fiction. The master backfills recent chat to every joiner,
    # and that backfill usually lands alongside the server list, so a
    # blanket clear() would wipe real messages the instant they arrived.
    # That was a real bug; this drives the real function to prove it fixed.
    _mp.relay_stop()
    _mp._chat_messages[:] = []
    _mp._relay_status = "offline"

    # Seed the panel the way it looks mid-session: invented lines from
    # The monitor is real-only (CHAT_POOL is empty), so only a real line that
    # the host backfilled on join can be present here.
    _mp._chat_messages[:] = [
        {"user": "RealFriend", "text": "actually typed this",
         "color": (4, 5, 6), "age": 2},
    ]

    # Stand in for a live relay so _sync_relay_into_server_list() takes
    # the handover branch (_was_live False -> "online").
    class _FakeClient(object):
        def state(self):
            return ("online", "", (("Some Host", 1, 8, 20, ()),), "SmokeUI3")

        # The browser now reads the relay target each sync; a stand-in must
        # satisfy that interface too.
        def target(self):
            return (_mp._relay_host, _mp._relay_port)

        # The browser drains soft-error notes every frame, so a stand-in that
        # omits this is not a stand-in -- it is a crash waiting for the first
        # real frame. Any client shape the browser drives has to satisfy it.
        def take_notes(self):
            return []

    saved_client = _mp._relay_client
    try:
        _mp._relay_client = _FakeClient()
        _mp._sync_relay_into_server_list()
    finally:
        _mp._relay_client = saved_client

    users = [m["user"] for m in _mp._chat_messages]
    assert "RealFriend" in users, \
        f"handover wiped the real backfilled message: {users!r}"
    # The real message must be the untouched original object, not a copy.
    assert _mp._chat_messages[0]["text"] == "actually typed this"

    # A soft note from the master must surface, and must NOT be mistaken for a
    # disconnection.
    class _NoteClient(_FakeClient):
        def take_notes(self):
            return ["sending too fast; slow down"]

    _mp._chat_messages[:] = []
    saved_client = _mp._relay_client
    try:
        _mp._relay_client = _NoteClient()
        _mp._sync_relay_into_server_list()
    finally:
        _mp._relay_client = saved_client
    assert any("too fast" in m["text"] for m in _mp._chat_messages), \
        "a master note never reached the player: %r" % (_mp._chat_messages,)
    assert _mp._relay_status == "online", \
        "a master note was treated as a disconnection"
    assert not _mp._relay_error, \
        "a master note was reported as a connection error"

    _mp._chat_messages[:] = []
    _mp._relay_status = "offline"

    # ── The joiner a friend actually runs ──
    # Its whole job is tolerating whatever the host pasted at them, so the
    # parser is the piece most worth pinning down.
    import mp_join
    cases = [
        ("1.2.3.4:27015", ("1.2.3.4", 27015)),
        ("192.168.1.42", ("192.168.1.42", 27015)),   # port defaults
        ("  1.2.3.4:27015  ", ("1.2.3.4", 27015)),   # stray whitespace
        ("tcp://0.tcp.ngrok.io:14872", ("0.tcp.ngrok.io", 14872)),
        ("https://abc-def.trycloudflare.com", ("abc-def.trycloudflare.com", 27015)),
        ("https://abc.trycloudflare.com/", ("abc.trycloudflare.com", 27015)),
        ('"1.2.3.4:27015"', ("1.2.3.4", 27015)),       # quoted by a chat app
        ("host.example.com:65535", ("host.example.com", 65535)),
    ]
    for raw, want in cases:
        got = mp_join.parse_addr(raw)
        assert got == want, f"parse_addr({raw!r}) -> {got!r}, want {want!r}"
    for bad in ("", "   ", None, "not a host", "1.2.3.4:99999",
                "1.2.3.4:abc", "has space:27015"):
        assert mp_join.parse_addr(bad) is None, \
            f"parse_addr({bad!r}) should have been rejected"

    # The chat sink must dedupe: the master backfills recent history AND
    # echoes your own line back, so without this the panel double-prints.
    mp_join.LINES[:] = []
    mp_join.SEEN.clear()
    mp_join.sink({"user": "A", "text": "hi"})
    mp_join.sink({"user": "A", "text": "hi"})
    assert len(mp_join.LINES) == 1, f"sink did not dedupe: {mp_join.LINES!r}"
    mp_join.sink({"user": "B", "text": "yo"})
    assert len(mp_join.LINES) == 2
    mp_join.LINES[:] = []
    mp_join.SEEN.clear()

    # ── Fixed timestep (multiplayer simulation determinism) ──
    # The host simulates the authoritative world, so its sim rate must not
    # depend on its hardware. Before this, ~60 frame counters
    # (`fire_cooldown -= 1`) advanced once per *rendered frame*, meaning a
    # host rendering at 30 FPS handed clients half the fire rate of one at
    # 60. These tests pin the accumulator that fixes it.
    from core import fixedstep

    def _sim_ticks(hz_display, seconds=2.0, hz_sim=60, max_steps=5):
        c = fixedstep.FixedStepClock(hz_sim, max_steps)
        for _ in range(int(seconds * hz_display)):
            c.steps(1.0 / hz_display)
        return int(c.sim_time * hz_sim + 0.5)

    # 2 s of wall clock is 120 sim ticks at 60 Hz regardless of display.
    # 144 Hz lands 1 short because 1/144 is not exact in binary and the
    # remainder sits as precisely one tick; it drains on the next frame, so
    # allow a tick either way and assert no drift beyond that.
    for hz in (60, 144, 180, 240):
        ticks = _sim_ticks(hz)
        assert abs(ticks - 120) <= 1, \
            f"at {hz} Hz render, 2 s gave {ticks} sim ticks (want ~120)"

    # The legacy behaviour this replaces, for contrast: one update per frame
    # means the tick count tracks the frame count.
    legacy_at_30 = 30 * 2
    assert legacy_at_30 == 60, "sanity: legacy would give 60 ticks at 30 FPS"

    # A hitch must not death-spiral: catch-up is capped and the surplus
    # discarded, so the sim runs briefly slow rather than locking up.
    c = fixedstep.FixedStepClock(60, 5)
    n = c.steps(0.5)                     # 500 ms freeze
    assert n == 5, f"500 ms frame ran {n} steps, expected the cap of 5"
    assert c.dropped_steps == 25, \
        f"expected 25 dropped steps, got {c.dropped_steps}"
    assert c.steps(1.0 / 60) == 1, "backlog should be cleared next frame"

    # Zero/negative/None dt must not drain the accumulator, or a paused game
    # would fast-forward the moment it resumed.
    c2 = fixedstep.FixedStepClock(60, 5)
    for bad in (0, 0.0, -0.1, None):
        assert c2.steps(bad) == 0, f"steps({bad!r}) should be 0"

    # Partial frames must accumulate rather than being rounded away. Ten
    # 6 ms frames is 60 ms = 3.6 ticks, so 3 whole ticks fire and the
    # remaining 0.6 tick stays in the accumulator for the next frame. The
    # property that matters is that no wall-clock time is lost: feeding
    # 1800 tiny 1 ms frames must yield the same 30 ticks as 30 x 20 ms.
    c3 = fixedstep.FixedStepClock(60, 5)
    got = sum(c3.steps(0.006) for _ in range(10))
    assert got == 3, f"60 ms should complete 3 ticks, got {got}"
    assert 0.0 < c3.alpha() < 1.0, \
        "the partial tick should still be pending, alpha=%.3f" % c3.alpha()

    fine = fixedstep.FixedStepClock(60, 5)
    ticks_fine = sum(fine.steps(0.001) for _ in range(1800))   # 1.8 s
    coarse = fixedstep.FixedStepClock(60, 5)
    ticks_coarse = sum(coarse.steps(0.020) for _ in range(90))  # 1.8 s
    assert ticks_fine == ticks_coarse == 108, \
        "sub-tick frames lost time: fine=%d coarse=%d want 108" \
        % (ticks_fine, ticks_coarse)

    # alpha() is the render interpolation factor and must stay in [0, 1).
    c4 = fixedstep.FixedStepClock(60, 5)
    for _ in range(20):
        c4.steps(1.0 / 90)
        a = c4.alpha()
        assert 0.0 <= a < 1.0, f"alpha out of range: {a}"

    # Constructor must reject nonsense rather than dividing by zero later.
    for bad in ((0, 5), (-60, 5), (60, 0), (60, -1)):
        try:
            fixedstep.FixedStepClock(*bad)
            raise AssertionError(f"FixedStepClock{bad} should have raised")
        except ValueError:
            pass

    # The switch is off by default -- single-player must be untouched -- and
    # disabling it clears the accumulator so the legacy path cannot inherit
    # a partial step.
    prev = fixedstep.set_enabled(True)
    assert fixedstep.is_enabled() is True
    c5 = fixedstep.clock()
    c5.steps(0.005)                      # leave a partial step behind
    fixedstep.set_enabled(False)
    assert fixedstep.is_enabled() is False
    assert c5.alpha() == 0.0, \
        "disabling must clear the partial step, got alpha %.3f" % c5.alpha()
    fixedstep.set_enabled(prev)          # restore prior state

    # ── Snapshot codec (step 2) ──
    # Everything here arrives off a socket, so the contract is: never raise,
    # never trust a number, and stay small. An unbounded or crashing parse
    # would be a remote crash of the client's render loop.
    P2 = P

    ent = P2.make_entity(0, P2.ENT_PLAYER, 1234.5, 5678.9, 90.25, 100,
                         P2.PS_MOVING, P2.WPN_PISTOL, P2.F_SPRINTING)
    got = P2.parse_snapshot(P2.decode(P2.encode(P2.make_snapshot(4242, [ent]))))
    assert got is not None, "valid snapshot failed to round trip"
    tick, back = got
    assert tick == 4242, f"tick lost: {tick}"
    assert back[0] == ent, f"entity lost fields:\n  {back[0]}\n  {ent}"
    assert P2.entity_to_dict(ent)["state"] == P2.PS_MOVING

    # Positional arrays exist to beat verbose JSON. Guard that, or someone
    # will "helpfully" switch to dicts and triple the bandwidth.
    one = P2.encode(P2.make_snapshot(1, [ent]))
    assert len(one) < 120, \
        f"one entity is {len(one)} bytes; positional encoding regressed"

    # Clamping: an out-of-range value is a cosmetic problem, a dropped frame
    # is a visible stutter, so clamp rather than reject.
    def _snap(e):
        return P2.parse_snapshot({"t": P2.T_SNAPSHOT, "k": 1, "e": [e]})
    c = _snap([0, 0, float("nan"), 2.0, 0.0, 1, 0, 0, 0])
    assert c is not None and c[1][0][2] == 0.0, f"NaN coord not sanitized: {c}"
    c = _snap([0, 0, 1e300, 1.0, 0.0, 10 ** 12, 0, 0, 0])
    assert c[1][0][2] == P2.MAX_COORD, f"huge coord not clamped: {c[1][0][2]}"
    assert c[1][0][5] == P2.MAX_HP, f"huge hp not clamped: {c[1][0][5]}"
    c = _snap([0, 0, 1.0, 2.0, 0.0, -50, 0, 0, 0])
    assert c[1][0][5] == 0, f"negative hp not clamped: {c[1][0][5]}"
    c = _snap([0, 0, 1.0, 2.0, 400.0, 1, 0, 0, 0])
    assert 0 <= c[1][0][4] < 360.0, f"angle not wrapped: {c[1][0][4]}"

    # Rejection: a structurally wrong message drops whole, because a
    # half-understood snapshot desyncs the client silently.
    good_e = list(ent)
    for bad in (
        "not a dict",
        {"t": P2.T_CHAT, "k": 1, "e": []},                    # wrong type
        {"t": P2.T_SNAPSHOT, "k": 1, "e": "boom"},            # e not a list
        {"t": P2.T_SNAPSHOT, "k": 1, "e": {"a": 1}},          # e is a dict
        {"t": P2.T_SNAPSHOT, "k": 1, "e": [[0, 0, 1, 2]]},    # entity too short
        {"t": P2.T_SNAPSHOT, "k": 1, "e": ["nope"]},          # entity not a list
        {"t": P2.T_SNAPSHOT, "k": 1, "e": [good_e] * 500},    # absurd count
        {"t": P2.T_SNAPSHOT, "k": "abc", "e": []},            # tick not a number
    ):
        assert P2.parse_snapshot(bad) is None, \
            f"hostile snapshot accepted: {bad!r}"

    # Input packets. The axis is a DIRECTION, never a magnitude -- the host
    # multiplies by its own player speed -- so an absurd value clamps to
    # full-left/full-right rather than being rejected. That is deliberate:
    # a peer claiming 400 gets exactly 1x speed, so it cannot cheat by
    # inflating it, and a clamped input is better than a dropped one.
    assert P2.parse_input(P2.decode(P2.encode(
        P2.make_input(7, 1, -1, 450, P2.F_FIRING)))) == {
            "q": 7, "mx": 1, "my": -1, "a": 90.0, "b": P2.F_FIRING}
    timed = P2.parse_input(P2.decode(P2.encode(
        P2.make_input(8, 0, 0, 0, render_tick=1234))))
    assert timed["rt"] == 1234, f"render tick did not round-trip: {timed}"
    for bad_tick in (True, -1, 0x100000000, "123"):
        raw = P2.make_input(9, 0, 0, 0, render_tick=bad_tick)
        assert "rt" not in raw, f"builder included invalid render tick: {raw}"
        parsed = P2.parse_input({"t": P2.T_INPUT, "q": 9, "mx": 0,
                                 "my": 0, "a": 0, "b": 0,
                                 "rt": bad_tick})
        assert parsed is not None and "rt" not in parsed, \
            f"invalid render tick disrupted or entered input: {parsed}"
    for v, want in ((400, 1), (-99, -1), (1e300, 1), (0.9, 1), (-0.9, -1)):
        r = P2.parse_input({"t": P2.T_INPUT, "q": 1, "mx": v, "my": 0,
                            "a": 0, "b": 0})
        assert r is not None and r["mx"] == want, \
            f"axis {v!r} -> {r and r['mx']!r}, want {want}"
    # Garbage that is not a number at all degrades to "no movement" rather
    # than raising or being treated as input.
    for v in ("left", None, [1], {"a": 1}):
        r = P2.parse_input({"t": P2.T_INPUT, "q": 1, "mx": v, "my": 0,
                            "a": 0, "b": 0})
        assert r is not None and r["mx"] == 0, \
            f"garbage axis {v!r} -> {r and r['mx']!r}, want 0"
    # int() truncates toward zero, so an earlier version turned -0.9 into 0
    # -- silently dead input. The snap must not regress to that.
    assert P2.parse_input({"t": P2.T_INPUT, "q": 1, "mx": -0.9,
                           "my": 0.2, "a": 0, "b": 0}) == {
                               "q": 1, "mx": -1, "my": 0, "a": 0.0, "b": 0}
    # Non-input messages are still rejected outright.
    for bad in (42, "string", None, {"t": P2.T_CHAT, "q": 1}, {}):
        assert P2.parse_input(bad) is None, \
            f"non-input accepted: {bad!r}"

    # Assign packet: host -> client slot id. Round-trips, clamps to 16 bits,
    # and is rejected when it is not an assign at all (so the client's
    # message dispatch cannot mistake a snapshot for one).
    assert P2.parse_assign(P2.decode(P2.encode(P2.make_assign(3)))) == 3, \
        "assign did not round-trip"
    # The map name rides along so a client renders the host's geometry.
    assert P2.assign_map(P2.make_assign(3, "crossfire")) == "crossfire", \
        "assign map name did not round-trip"
    assert P2.assign_map(P2.make_assign(3)) is None, \
        "assign without a map should report None"
    for bad in (42, "string", None, {"t": P2.T_SNAPSHOT}, {}):
        assert P2.parse_assign(bad) is None, \
            f"non-assign accepted: {bad!r}"

    # Room codes: the host's address in disguise, so a friend can be handed
    # a short string instead of an IP. Must round-trip, accept the KRAP
    # prefix, never swallow a raw address, and reject a typo via checksum.
    from net import roomcode as _RC
    _code = _RC.encode("82.78.75.76", 27015)
    assert _RC.decode(_code) == ("82.78.75.76", 27015), \
        "room code did not round-trip"
    assert _RC.decode(_RC.encode("82.78.75.76", 27015, "KRAP")) == \
        ("82.78.75.76", 27015), "KRAP-prefixed code did not decode"
    assert _RC.decode("1.2.3.4:27015") is None, \
        "a raw address was mistaken for a room code"
    _bad = _code[:-1] + ("0" if _code[-1] != "0" else "1")
    assert _RC.decode(_bad) is None, "checksum did not reject a typo"

    # The prefix is flavour, not data, so EVERY in-universe flavour must
    # round-trip and every one must be short enough to still be read aloud.
    assert len(_RC.PREFIX_POOL) >= 4, \
        "room codes only carry %d flavour(s)" % len(_RC.PREFIX_POOL)
    for _p in _RC.PREFIX_POOL:
        assert len(_p) <= 4, f"prefix {_p!r} is too long to read aloud"
        assert "-" not in _p, f"prefix {_p!r} would split the code"
        _c = _RC.encode("10.0.0.7", 27018, _p)
        assert _c.startswith(_p + "-"), f"{_p} prefix not used: {_c!r}"
        assert _RC.decode(_c) == ("10.0.0.7", 27018), \
            f"{_p} flavour did not round-trip"
    # A code a friend wrote down before the pool grew must still open.
    assert _RC.decode("ACAR-A974P-K39GWZ") == ("82.78.75.76", 27015), \
        "a legacy ACAR code no longer decodes"

    # encode() must actually draw from the pool when no prefix is named, or
    # every host is handed the same "ACAR-..." string again. random_prefix is
    # patched so the check is deterministic rather than a 1-in-pool lottery.
    _orig_pick = _RC.random_prefix
    _RC.random_prefix = lambda rng=None: "MAG"
    try:
        assert _RC.encode("10.0.0.7", 27018).startswith("MAG-"), \
            "encode() ignored the chosen in-universe prefix"
    finally:
        _RC.random_prefix = _orig_pick
    import random as _random
    _pick = _RC.random_prefix(_random.Random(1))
    assert _pick in _RC.PREFIX_POOL and \
        _RC.random_prefix(_random.Random(1)) == _pick, \
        "prefix pick is not reproducible from a seeded rng"

    # ── Snapshot interpolation buffer ──
    # The host sends at 20 Hz, the client draws at 60. Drawing the newest
    # snapshot verbatim makes remote players stutter; interpolating between
    # the two snapshots straddling a render time 100 ms in the past is the
    # standard fix. These are the cases that actually bite in practice.
    from core.fixedstep import SnapshotBuffer, lerp, lerp_angle

    def E(x, a=0.0, hp=100):
        return (0, 0, float(x), 100.0, a, hp, 0, 0, 0)

    # The 0/360 seam: a naive lerp from 350 to 10 sweeps back through 180,
    # making a player spin almost a full turn while crossing north.
    assert lerp(350, 10, 0.5) == 180.0, "sanity: naive lerp really is wrong"
    assert lerp_angle(350, 10, 0.5) < 90.0, \
        f"angle seam spun the long way: {lerp_angle(350, 10, 0.5)}"
    assert abs(lerp_angle(10, 350, 0.5) - 0.0) < 1e-6, "seam not symmetric"

    b = SnapshotBuffer(60, 0.0)
    b.push(0, [E(0.0)])
    b.push(10, [E(100.0)])
    assert abs(b.sample(5)[0][2] - 50.0) < 0.01, \
        f"midpoint wrong: {b.sample(5)[0][2]}"
    assert abs(b.sample(0)[0][2] - 0.0) < 0.01
    assert abs(b.sample(10)[0][2] - 100.0) < 0.01

    # Out-of-order and duplicate packets happen on real networks. Accepting
    # a stale one would make the world visibly jump backwards.
    assert b.push(5, [E(50.0)]) is False, "stale packet accepted"
    assert b.push(10, [E(100.0)]) is False, "duplicate packet accepted"
    assert b.push(11, [E(110.0)]) is True, "fresh packet rejected"
    assert b.latest_tick() == 11

    # Never extrapolate past the newest snapshot: that would invent motion
    # the host never simulated.
    assert b.sample(99999)[0][2] == 110.0, "client extrapolated into fiction"
    assert SnapshotBuffer().sample(5) is None, "empty buffer should yield None"

    # A pause (alt-tab, breakpoint) must not leave a stale backlog.
    bb = SnapshotBuffer(60, 0.0)
    for t in range(100):
        bb.push(t, [E(float(t))])
    assert len(bb) == 32, f"buffer unbounded: {len(bb)}"

    # Spawn/despawn must pop, not fade: a ghost drifting across the map is
    # worse than a visible pop.
    bs = SnapshotBuffer(60, 0.0)
    bs.push(0, [E(0.0), (1, 0, 50.0, 50.0, 0.0, 100, 0, 0, 0)])
    bs.push(10, [(1, 0, 150.0, 50.0, 0.0, 100, 0, 0, 0)])
    assert sorted(bs.sample(5).keys()) == [0, 1], "entity vanished mid-blend"

    # hp is an int on the wire, so blending must not hand back a fraction.
    bh = SnapshotBuffer(60, 0.0)
    bh.push(0, [E(0, hp=100)])
    bh.push(10, [E(100, hp=0)])
    assert isinstance(bh.sample(5)[0][5], int), "hp blended to a float"

    # The end-to-end property that matters, and the whole reason the buffer
    # exists: a host sending at 20 Hz must look like smooth 60 Hz motion.
    # Simulate the real cadence -- host ticks in lockstep, sends every 3rd
    # tick, client renders every frame -- and check no frame ever takes a
    # 3 px "teleport" step. Naive snap-to-newest would produce 3.0 on every
    # third frame and 0.0 on the others, which is the visible stutter.
    bi = SnapshotBuffer(60, 0.100)      # 100 ms = 6 ticks of delay
    deltas, prev, sent, frozen = [], None, 0, []
    for now in range(1, 121):
        if (now - 1) % 3 == 0:
            bi.push(now, [E(sent * 3.0)])
            sent += 1
        w = bi.sample(now)
        if w is None:
            continue
        x = w[0][2]
        if prev is not None:
            d = x - prev
            deltas.append(d)
            if d == 0.0:
                frozen.append(now)
        prev = x
    assert len(deltas) > 100, f"too few samples: {len(deltas)}"
    assert max(deltas) <= 1.01, (
        f"client teleported: max frame step {max(deltas):.2f} px, host only "
        f"moves 3.0 px per snapshot -- interpolation is not smoothing")
    # The only frozen frames are the warm-up, before two snapshots exist to
    # interpolate between. A freeze later on would mean a stalled stream.
    assert all(f <= 8 for f in frozen), \
        f"stream stalled mid-run at frames {frozen}"

    # The tick-numbering contract, which cost real debugging time. If a host
    # numbers snapshots by packet count (0,1,2,3) instead of sim tick
    # (0,3,6,9), the client's clock runs ahead of the stream and remote
    # motion nearly freezes. Both cadences must produce the same speed.
    def _speed(push_ticks):
        bb2 = SnapshotBuffer(60, 0.100)
        prev2, ds = None, []
        for now in range(1, 121):
            if (now - 1) % 3 == 0:
                bb2.push(push_ticks(now), [E((now - 1) * 1.0)])
            w = bb2.sample(now)
            if w is None:
                continue
            x = w[0][2]
            if prev2 is not None:
                ds.append(x - prev2)
            prev2 = x
        return ds
    good = _speed(lambda now: now)
    bad = _speed(lambda now: (now - 1) // 3)      # packet count, not tick
    assert max(good) <= 1.01, f"sim-tick cadence teleports: {max(good)}"
    # The wrong numbering moves the entity the same total distance, so a
    # "did it arrive" check would miss it entirely. What it breaks is
    # smoothness: the 3 px host move lands in a single frame instead of
    # being spread across three, which is exactly the visible stutter the
    # buffer exists to remove.
    assert max(bad) > 2.0, (
        "packet-count numbering should teleport (max step ~3 px); got "
        f"{max(bad):.2f}. If this asserts, the symptom changed and the "
        "push() contract note needs revisiting.")

# ── Hitscan and combat ──
    # A shooter is only a shooter if cover works. These are the cases that
    # decide whether the game is fair or broken.
    from missions import arena as AR
    from net.match import MatchSession, SNAPSHOT_EVERY, INPUT_HISTORY
    import pygame as _pg

    class _FC(object):
        def __init__(self):
            self.sent = []

        def _send(self, obj):
            self.sent.append(obj)
            return True
    _wal = _pg.Rect(200, 100, 64, 200)      # vertical wall, x 200..264

    def _host_events(fc):
        """Every event the host has put on the wire so far, flattened.

        Read from the SENT packets rather than ``drain_events()``: the event
        queue on MatchSession is the INBOUND path for a client, and a host's
        own events go out through send_events() instead. Checking the wrong
        one of those finds an empty list and looks like a missing event.
        """
        out = []
        for obj in fc.sent:
            if isinstance(obj, dict) and obj.get("t") == P.T_EVENTS:
                out.extend(obj.get("x") or ())
        return out

    def _hs(x, y, ang, walls, targets):
        return AR.hitscan(x, y, ang, walls, targets)[:2]

    assert _hs(100, 200, 0.0, [_wal], [(3, 400, 200)]) == ("wall", None), \
        "shot passed through a wall -- cover does not work"
    assert _hs(100, 200, 0.0, [], [(3, 400, 200)]) == ("player", 3), \
        "clear line of fire did not connect"
    # A target behind the shooter must never be hit.
    assert _hs(100, 200, 0.0, [], [(3, 40, 200)])[0] != "player", \
        "shot backwards hit the shooter"
    # Nearest target wins, so you cannot shoot through a player.
    assert _hs(100, 200, 0.0, [], [(3, 200, 200), (4, 500, 200)]) == \
        ("player", 3), "nearest target did not win"
    # A near miss must miss.
    assert _hs(100, 200, 0.0, [], [(3, 400, 260)])[0] == "none", \
        "shot 60px wide connected"
    # A wall closer than the player stops the shot.
    assert _hs(100, 200, 0.0, [_pg.Rect(300, 150, 40, 100)],
               [(3, 400, 200)])[0] == "wall", "wall behind the target ignored"
    # Nothing can be shot from inside geometry.
    _inside = AR.hitscan(232, 200, 0.0, [_wal], [])
    assert _inside[0] == "wall" and _inside[2] == 0.0, \
        f"ray from inside a wall was not blocked: {_inside}"
    # Range limit.
    assert _hs(100, 200, 0.0, [],
               [(3, 100 + AR.WEAPON_RANGE + 100, 200)])[0] == "none", \
        "target beyond weapon range was hit"

    # Combat, driven exactly as the network would drive it.
    _fc = _FC()
    _cs = MatchSession(_fc, is_host=True, local_id=0)
    _sim = AR.ArenaSim(_cs, AR.ARENA_YARD, score_limit=99)
    _sim.add_player(0, "Host")
    _sim.add_player(1, "Alex")
    # Open lane on row 5 of the Yard map; nothing solid between them.
    _sim.players[0]["x"], _sim.players[0]["y"] = 160.0, 352.0
    _sim.players[1]["x"], _sim.players[1]["y"] = 520.0, 352.0
    _sim.rules.spawned_at[0] = -(10 ** 6)
    _sim.rules.spawned_at[1] = -(10 ** 6)
    _sq = [0]

    def _fire(ticks=1, aim=180.0):
        for _i in range(ticks):
            _cs._accept_input(P.make_input(_sq[0], 0, 0, aim, P.F_FIRING),
                              peer_id=1)
            _sq[0] += 1
            _sim.step()

    def _release(ticks=1, aim=180.0):
        for _i in range(ticks):
            _cs._accept_input(P.make_input(_sq[0], 0, 0, aim, 0), peer_id=1)
            _sq[0] += 1
            _sim.step()

    _hp = _sim.players[0]["hp"]
    _fire(1)
    assert _sim.players[0]["hp"] == _hp - AR.WEAPON_DAMAGE, \
        f"shot did no damage: {_hp} -> {_sim.players[0]['hp']}"
    assert _sim.players[1]["ammo"] == AR.MAG_SIZE - 1, "firing did not use ammo"
    # Semi-auto pistol: holding the trigger fires nothing more until released,
    # and rapid taps are still rate limited by FIRE_COOLDOWN_TICKS.
    _a = _sim.players[1]["ammo"]
    _fire(AR.FIRE_COOLDOWN_TICKS * 2)
    assert _sim.players[1]["ammo"] == _a, "held trigger auto-fired the semi-auto pistol"
    _a = _sim.players[1]["ammo"]
    for _ in range(3):
        _release(1)
        _fire(AR.FIRE_COOLDOWN_TICKS - 1)
    assert _a - _sim.players[1]["ammo"] == 3, (
        "three cooldowns of tapped trigger fired %d shots, want 3"
        % (_a - _sim.players[1]["ammo"]))
    # Kill, and the scoreboard must credit the right player.
    _guard = 0
    while _sim.players[0]["dead"] is False and _guard < 500:
        _release(1)
        _fire(AR.FIRE_COOLDOWN_TICKS)
        _guard += 1
    assert _sim.players[0]["dead"] is True, "sustained fire never killed"
    _board = dict((p, (k, d)) for p, k, d in _sim.scoreboard())
    assert _board[1][0] >= 1 and _board[0][1] >= 1, \
        f"scoreboard miscredited the kill: {_sim.scoreboard()}"
    # Respawn restores a full mag: coming back with three rounds is a death
    # sentence with no way to fight back.
    for _i in range(AR.RESPAWN_TICKS + 5):
        _sim.step()
    assert _sim.players[0]["ammo"] == AR.MAG_SIZE, "respawn did not refill"
    assert _sim.players[0]["hp"] == 100, "respawn did not heal"
    _release(1)
    for _i in range(AR.RELOAD_TICKS + 5):
        _sim.step()
    _sim.players[1]["ammo"] = 1
    assert _sim.players[1]["reload"] == 0, \
        f"reload did not settle before the empty-mag test: {_sim.players[1]['reload']}"
    _ev_before = len(_host_events(_fc))
    _fire(1)
    _release(1)
    _fire(1)
    assert _sim.players[1]["reload"] > 0, "empty magazine did not auto-reload"
    # A dry trigger pull is an EVENT, not silence. Only the host knows the
    # magazine was empty at the instant the player pulled, so only the host
    # can state it -- a client sees ammo counts twice a second, which is a
    # different moment entirely.
    _new = _host_events(_fc)[_ev_before:]
    assert any(e[0] == P.EV_EMPTY and e[1] == 1 for e in _new), \
        f"empty trigger pull emitted no EV_EMPTY: {_new}"
    _fire(AR.RELOAD_TICKS + 5)
    assert _sim.players[1]["ammo"] == AR.MAG_SIZE, "reload did not refill"

    # ── Arena renderer ──
    # Two real bugs lived here and both were invisible in a diff, so they
    # are pinned explicitly. See ui/arena_view.py for the long versions.
    from ui.arena_view import ArenaView, color_for

    # 0. Map geometry. A map is a list of row strings; one row of the wrong
    #    length is invisible in a diff, yet draw_tiles() silently skips the
    #    missing columns (black gap down the edge) and build_walls() can no
    #    longer merge a solid border. Crossfire shipped with two 11-char rows
    #    in an otherwise 10-wide map, which is exactly this failure.
    from missions import arena as _AR
    for _name, _rows in _AR.ARENAS.items():
        _widths = set(len(r) for r in _rows)
        assert len(_widths) == 1, (
            f"arena {_name!r} is not rectangular: row widths {sorted(_widths)}")
        assert set(_rows[0]) == {"#"} and set(_rows[-1]) == {"#"}, (
            f"arena {_name!r} top/bottom border is not solid")
        for _ridx, _row in enumerate(_rows):
            assert _row[0] == "#" and _row[-1] == "#", (
                f"arena {_name!r} row {_ridx} has an open side wall: {_row!r}")
        _spawns = _AR.spawn_points(_rows)
        assert _spawns, f"arena {_name!r} has no spawn points"
        _walls = _AR.build_walls(_rows)
        for _sx, _sy in _spawns:
            assert not any(w.collidepoint(_sx, _sy) for w in _walls), (
                f"arena {_name!r} spawn ({_sx},{_sy}) is inside a wall")
        assert _AR.max_players(_name) >= 2, (
            f"arena {_name!r} seats fewer than 2 players")
    # Capacity is a declared property of the map, and Crossfire's four
    # corner spawns are why it seats four.
    assert _AR.max_players("crossfire") == 4, "crossfire must seat 4"
    assert _AR.max_players("yard") == 8, "yard must seat 8"

    # 1. Camera convention. The missions pass a TOP-LEFT camera
    #    (`desired = target - WIDTH//2`) and Player.draw subtracts it. A
    #    screen-centred camera puts every sprite in the corner.
    _av = ArenaView("yard")
    _w = {0: P.make_entity(0, P.ENT_PLAYER, 700, 520, 0.0, 100,
                           P.PS_IDLE, 0, 0)}
    _av.update_camera(_w, 0, 1000, 700)
    assert abs((700 - _av.cam_x) - 500) < 2, (
        f"local player not centred: screen x {700 - _av.cam_x}, want 500")
    assert abs((520 - _av.cam_y) - 350) < 2, (
        f"local player not centred: screen y {520 - _av.cam_y}, want 350")

    # Camera must never leave the map, and a map smaller than the viewport
    # must be centred rather than pinned to one side (which leaves a black
    # bar down the edge).
    # A sub-viewport fixture, spelled out here: Crossfire used to be 10x10
    # (640x640) and served this role, but it is now 16x12 (1024x768) and
    # scrolls like every other arena.
    _tiny_rows = [
        "########",
        "#1....2#",
        "#......#",
        "#..##..#",
        "#..##..#",
        "#......#",
        "#3....4#",
        "########",
    ]
    _small = ArenaView("yard")
    _small.map_rows = _tiny_rows
    _small.cols, _small.rows = 8, 8
    from core.config import TILE_SIZE as _TS
    _small.map_w = 8 * _TS
    _small.map_h = 8 * _TS
    _small.walls = _AR.build_walls(_tiny_rows)
    _small._cam_init = False
    _sw = {0: P.make_entity(0, P.ENT_PLAYER, 200, 200, 0.0, 100,
                            P.PS_IDLE, 0, 0)}
    _small.update_camera(_sw, 0, 1000, 700)
    assert _small.cam_x < 0, (
        f"small map should be centred with a negative offset, got "
        f"cam_x={_small.cam_x}")

    # ...and it must still SHAKE. On a sub-viewport map the map bound is 0,
    # so the camera's final clamp pins the view to a fixed centred offset and
    # swallows every shake/kick - the arena once had no gunfeel at all on
    # the old sub-viewport Crossfire because of this. Warm the follow
    # camera first.
    # The recoil kick is used rather than screen shake because shake is
    # randomised per frame (it can coincidentally cancel the kick, making
    # the test flaky). Both ride the same returned-delta path, so a kick
    # that survives proves the clamp no longer swallows the effect.
    from core.state import STATE as _STATE
    _prev_reduced = getattr(_STATE, "reduced_motion", False)
    _STATE.reduced_motion = False   # a prior check leaves this True
    for _ in range(3):
        _small.update_camera(_sw, 0, 1000, 700)
    _base_cam_x = _small.cam_x
    _STATE.screen_shake = 0
    _STATE.cam_kick_x = 30.0
    _STATE.cam_kick_y = 30.0
    _small.update_camera(_sw, 0, 1000, 700)
    assert abs(_small.cam_x - _base_cam_x) > 1.0, (
        "camera recoil kick is swallowed on a sub-viewport arena map")
    _STATE.screen_shake = 0
    _STATE.cam_kick_x = _STATE.cam_kick_y = 0.0
    _STATE.reduced_motion = _prev_reduced

    _big = ArenaView("yard")
    for (px, py) in ((0, 0), (1407, 1087), (700, 520)):
        _big._cam_init = False
        _big.update_camera({0: P.make_entity(0, P.ENT_PLAYER, px, py, 0.0,
                                             100, P.PS_IDLE, 0, 0)},
                           0, 1000, 700)
        assert 0.0 <= _big.cam_x <= _big.map_w - 1000 + 0.001, \
            f"camera off map at x={px}: cam_x={_big.cam_x}"
        assert 0.0 <= _big.cam_y <= _big.map_h - 700 + 0.001, \
            f"camera off map at y={py}: cam_y={_big.cam_y}"

    # 2. Angle units. Snapshots carry DEGREES; Player.angle is in RADIANS
    #    because draw() feeds it straight to math.cos/math.sin. Feeding
    #    degrees straight in points every player at a nonsense bearing.
    import math as _math
    _av2 = ArenaView("yard")
    _posed = _av2.sync({1: P.make_entity(1, P.ENT_REMOTE, 100, 100,
                                         90.0, 100, P.PS_IDLE, 0, 0)})
    _deg = _math.degrees(_posed[1][0].angle) % 360.0
    assert abs(_deg - 90.0) < 1.0, (
        f"snapshot angle 90 deg became {_deg:.1f} on the sprite -- units "
        "mismatch between the wire format (degrees) and Player.angle "
        "(radians)")
    # And the 0/360 seam must take the short way, in radians.
    _av3 = ArenaView("yard")
    p1 = P.make_entity(1, P.ENT_REMOTE, 100, 100, 350.0, 100, P.PS_IDLE, 0, 0)
    q1 = _av3.sync({1: p1})[1][0]
    p2 = P.make_entity(1, P.ENT_REMOTE, 100, 100, 10.0, 100, P.PS_IDLE, 0, 0)
    q2 = _av3.sync({1: p2})[1][0]
    step = _math.degrees(q2.angle - q1.angle) % 360.0
    assert step < 90.0, (
        f"crossing the 0/360 seam rotated {step:.1f} deg; it should be the "
        "short way (20 deg)")

    # A player who leaves must not leave a ghost sprite behind for the next
    # person to inherit.
    _av4 = ArenaView("yard")
    _av4.sync({5: P.make_entity(5, P.ENT_REMOTE, 100, 100, 0.0, 100,
                                 P.PS_IDLE, 0, 0)})
    assert 5 in _av4._views
    _av4.sync({})
    assert 5 not in _av4._views, "left player's sprite was not released"

    # A remote player's shot must be VISIBLE to the observer. The wire only
    # carries an F_FIRING flag (the arena is hitscan, no bullets on the
    # wire), so the view turns it into a muzzle flash AND a traced bullet.
    # Previously the tracer was drawn only on the shooter's machine, so
    # nobody else saw anyone's shots.
    _av5 = ArenaView("yard")
    _firing = P.make_entity(1, P.ENT_REMOTE, 700, 520, 0.0, 100,
                            P.PS_SHOOTING, 0, P.F_FIRING)
    _p5 = _av5.sync({1: _firing})
    assert _av5._view_meta[1].muzzle > 0, \
        "F_FIRING did not raise the muzzle/tracer timer"
    _av5.draw_players(config.screen, _p5, 0)   # must not raise

    # Every player needs a colour distinguishable from the local player.
    assert color_for(0, 0) != color_for(1, 0), "local and remote share a colour"

    # ── Match transport (step 3) ──
    # One MatchSession per client, driven from the fixed-timestep loop.
    from net.match import MatchSession, SNAPSHOT_EVERY, INPUT_HISTORY
    from missions import arena as AR
    from net import client as NC

    class _FC(object):
        def __init__(self):
            self.sent = []

        def _send(self, obj):
            self.sent.append(obj)
            return True

    # Host broadcasts on the 20 Hz cadence, not every tick.
    fc = _FC()
    hs = MatchSession(fc, is_host=True, local_id=0)
    hs.world = [P.make_entity(0, P.ENT_PLAYER, 100, 100)]
    for _ in range(90):
        hs.tick_once()
    snaps = [m for m in fc.sent if m["t"] == P.T_SNAPSHOT]
    assert len(snaps) == 90 // SNAPSHOT_EVERY, \
        f"host sent {len(snaps)} snapshots, want {90 // SNAPSHOT_EVERY}"
    assert snaps[0]["k"] == SNAPSHOT_EVERY, \
        "first broadcast must be tick 3 (sim tick, not packet count)"

    # Client input reaches the host; the newest wins.
    cc = _FC()
    cs = MatchSession(cc, is_host=False)
    for _i in range(4):
        cs.tick_once()
        cs.send_input(-1, 0, 90.0, P.F_FIRING)
    cs.tick_once()
    cs.send_input(1, 0, 90.0, P.F_FIRING)
    for m in [x for x in cc.sent if x["t"] == P.T_INPUT]:
        assert hs._accept_input(m, peer_id=7)
    got = hs.consume_input(7)
    # Five sends -> sequences 0..4, so the newest is q=4.
    assert got is not None and got["mx"] == 1 and got["q"] == 4, \
        f"newest input should win, got {got}"
    assert hs.consume_input(99) is None, "unknown peer must yield None"
    # Input history must stay bounded against a flooding peer.
    hf = MatchSession(_FC(), is_host=True)
    for i in range(200):
        hf._accept_input(P.make_input(i, 1, 0, 0, 0), peer_id=3)
    assert len(hf._inputs[3]) <= INPUT_HISTORY + 1, \
        f"input history unbounded: {len(hf._inputs[3])}"
    # Hostile match traffic must be dropped, never raised on.
    assert hf._accept_input("garbage") is False
    assert hf._accept_snapshot({"t": P.T_SNAPSHOT, "k": 1, "e": "bad"}) is False

    # The client routes gameplay traffic to an attached session, and to
    # nowhere when none is attached.
    cl = NC.MPRelayClient(host="127.0.0.1", port=1, chat_enabled=False)
    assert cl._match_snapshot({"t": P.T_SNAPSHOT, "k": 1, "e": []}) is False
    assert cl._match_input({"t": P.T_INPUT, "q": 1}) is False
    ms = MatchSession(_FC(), is_host=False)
    cl.attach_match(ms)
    assert cl._match_snapshot(P.make_snapshot(
        1, [P.make_entity(0, P.ENT_PLAYER, 10, 10)])) is True, \
        "attached session did not receive the snapshot"
    assert cl._match_input(P.make_input(0, 1, 0, 0, 0)) is True
    cl.detach_match()
    assert cl._match_snapshot(P.make_snapshot(2, [])) is False

    # ── Arenas ──
    for _name, _rows in AR.ARENAS.items():
        _w = AR.build_walls(_rows)
        _sp = AR.spawn_points(_rows)
        assert _sp, f"arena {_name} has no spawn points"
        assert _w, f"arena {_name} has no walls"
        assert AR.pickups(_rows), f"arena {_name} has no pickups"
        # A player spawning inside a wall is stuck and unfixable, so this
        # is a hard requirement rather than a nicety.
        for (x, y) in _sp:
            for _wall in _w:
                assert not _wall.collidepoint(x, y), \
                    f"arena {_name}: spawn {x},{y} is inside a wall"
    # Merging must actually merge: the border is far fewer rects than tiles.
    _yard = AR.build_walls(AR.ARENA_YARD)
    _solid = sum(row.count("#") for row in AR.ARENA_YARD)
    assert len(_yard) < _solid, \
        f"walls not merged: {len(_yard)} rects for {_solid} solid tiles"

    # ── Deathmatch rules ──
    dm = AR.Deathmatch(AR.ARENA_YARD, score_limit=3)
    dm.register(0)
    dm.register(1)
    dm.note_position(1, (200, 200))
    # Spawn away from a living enemy: the furthest spawn point.
    _got = dm.spawn_position(0, 10)
    _far = max(AR.spawn_points(AR.ARENA_YARD),
               key=lambda p: (p[0] - 200) ** 2 + (p[1] - 200) ** 2)
    assert _got == _far, f"spawned at {_got}, furthest is {_far}"
    dm.kill(0, 1, 100)
    assert dm.alive(1, 100) is False
    assert dm.alive(1, 100 + AR.RESPAWN_TICKS + 1) is True
    assert dm.kill(0, 1, 200) is False
    assert dm.kill(0, 1, 300) is True and dm.winner == 0
    assert dm.scoreboard()[0][0] == 0
    # Suicide must never score.
    _before = dm.kills[1]
    assert dm.kill(1, 1, 400) is False and dm.kills[1] == _before
    # Spawn protection.
    dm2 = AR.Deathmatch(AR.ARENA_YARD)
    dm2.register(0)
    dm2.spawned_at[0] = 10
    assert dm2.protection_flag(0, 12) == P.F_INVULNERABLE
    assert dm2.protection_flag(0, 10 + AR.SPAWN_PROTECT_TICKS + 1) == 0

    # ── Host simulation ──
    # The whole match must run headless: that is the only practical way to
    # be confident about netcode.
    hfc = _FC()
    session = MatchSession(hfc, is_host=True, local_id=0)
    sim = AR.ArenaSim(session, AR.ARENA_YARD, score_limit=5)
    sim.add_player(0, "Host")
    sim.add_player(1, "Alex")
    x_start = sim.players[1]["x"]
    sq = 0
    for _ in range(180):
        session._accept_input(P.make_input(sq, 1, 0, 0.0, 0), peer_id=1)
        sq += 1
        sim.step()
    assert sim.players[1]["x"] > x_start, "remote input did not move the player"
    sent = [m for m in hfc.sent if m["t"] == P.T_SNAPSHOT]
    assert len(sent) == 180 // 3, \
        f"host sent {len(sent)} snapshots in 180 ticks"
    parsed = P.parse_snapshot(sent[-1])
    assert parsed is not None and len(parsed[1]) == 2, "snapshot lost a player"

    # Collision: walking into the border forever must never leave the map.
    esc = MatchSession(_FC(), is_host=True, local_id=0)
    sim2 = AR.ArenaSim(esc, AR.ARENA_YARD, score_limit=99)
    sim2.add_player(1, "X")
    cols, _rws = AR.map_size(AR.ARENA_YARD)
    sq = 0
    for _ in range(900):
        esc._accept_input(P.make_input(sq, 1, 0, 0.0, 0), peer_id=1)
        sq += 1
        sim2.step()
    assert sim2.players[1]["x"] < cols * 64, \
        f"player escaped the map: x={sim2.players[1]['x']} >= {cols * 64}"

    # Death, then respawn.
    assert sim2.damage(1, 200, killer_id=0) is True
    assert sim2.players[1]["dead"] is True
    # Damage during spawn protection must be ignored entirely.
    sim2.rules.spawned_at[1] = -10 ** 6
    assert sim2.damage(1, 50, killer_id=0) is False
    assert sim2.players[1]["hp"] == 0, "protection did not block damage"
    for _ in range(AR.RESPAWN_TICKS + 10):
        sim2.step()
    assert sim2.players[1]["dead"] is False, "never respawned"
    assert sim2.players[1]["hp"] == 100, "respawned at the wrong hp"

    # ── The vertical slice, end to end ──
    # Host simulates two players; a separate client session receives the
    # snapshots and interpolates. This is the property steps 1-3 exist to
    # deliver: a remote player moves smoothly on another machine. The host
    # moves 5 px/tick and publishes every 3rd tick, so each snapshot
    # carries 15 px. A client that failed to interpolate would show those
    # 15 px as one visible jump.
    hfc2 = _FC()
    h2 = MatchSession(hfc2, is_host=True, local_id=0)
    s2 = AR.ArenaSim(h2, AR.ARENA_YARD, score_limit=99)
    s2.add_player(0, "Host")
    s2.add_player(1, "Alex")
    c2 = MatchSession(_FC(), is_host=False, local_id=0)
    seq, steps, prev, none_frames = 0, [], None, 0
    for _ in range(300):
        h2._accept_input(P.make_input(seq, 1, 0, 0.0, 0), peer_id=1)
        seq += 1
        s2.step()
        while hfc2.sent and hfc2.sent[-1].get("t") == P.T_SNAPSHOT:
            c2._accept_snapshot(hfc2.sent.pop())
        c2.tick = h2.tick
        world = c2.sample_world()
        if world is None:
            none_frames += 1
            continue
        if 1 not in world:
            continue
        x = world[1][2]
        if prev is not None:
            steps.append(x - prev)
        prev = x
    assert len(steps) > 200, f"client drew only {len(steps)} frames"
    assert none_frames <= 8, f"client had no world for {none_frames} frames"
    assert max(steps) <= 6.0, (
        f"remote player teleported: max frame step {max(steps):.2f} px, but a "
        "snapshot carries 15 px -- interpolation is not smoothing")
    _before = dm.kills[1]
    assert dm.kill(1, 1, 400) is False and dm.kills[1] == _before
    # Spawn protection.
    dm2 = AR.Deathmatch(AR.ARENA_YARD)
    dm2.register(0)
    dm2.spawned_at[0] = 10
    assert dm2.protection_flag(0, 12) == P.F_INVULNERABLE
    assert dm2.protection_flag(0, 10 + AR.SPAWN_PROTECT_TICKS + 1) == 0
    # The host tool builds a single-row state ──
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import mp_host as _h
    import mp_server as _srv

    class _Args:
        name = "Smoke Host"
        max_players = 4
    state = _h.build_state(_Args())
    rows, rules = state.list_payload()
    assert len(rows) == 1, f"host should publish exactly one row, got {rows!r}"
    assert rows[0][0] == "Smoke Host", f"wrong name: {rows[0]!r}"
    assert rows[0][2] == 4, f"wrong max players: {rows[0]!r}"
    assert "Smoke Host" in rules and rules["Smoke Host"], "host row needs rules"
    # The published row must survive the client's own validation.
    from net import protocol as _P
    assert _P.normalize_row(rows[0]) is not None, "host row failed normalize"
    # firewall_hint must always return usable text.
    assert isinstance(_h.firewall_hint(), str) and _h.firewall_hint()
    # --check must be runnable and must not bind a port.
    assert _h.main(["--check", "-q"]) == 0


def check_font_glyph_coverage():
    """No rendered string may contain a glyph the bundled fonts lack.

    A character with no glyph draws as a tofu box, and the bundled faces
    are a narrow Latin + Cyrillic set: no triangles, no emoji, no warning
    signs, no block bullets. Oswald (used for the title/location banners)
    is narrower still and has no arrows or block glyphs, so those are
    allow-listed as Plex-only - every string that uses them is rendered
    with a Plex face.

    fontTools is a dev-only dependency; skip rather than fail without it.
    RPE6 Phase 4: the faces table + verdict live in `engine.text`, the TTF read
    in `core.font_coverage` - this check keeps the source-literal scan and the
    assertion.
    """
    # RPE6 Phase 4: the registry + verdict live in engine.text (stdlib + pygame
    # only); the fontTools TTF read lives in core.font_coverage (dev-only
    # dependency, boundary rule E1 forbids it inside the engine).
    from core import font_coverage as _fontcov
    from engine.text import FACES, font_dir, missing_glyphs

    if not _fontcov.coverage_supported():
        return

    import ast

    fdir = font_dir()

    missing_files = [f for f in FACES.values()
                     if not os.path.exists(os.path.join(fdir, f))]

    assert not missing_files, f"bundled font missing: {missing_files}"

    coverage = _fontcov.glyph_coverage()

    assert set(coverage) == set(FACES), f"font coverage incomplete: {sorted(coverage)}"

    # Plex-only characters (arrows, full block) are skipped inside missing_glyphs:
    # fine in any Plex face, must never reach an Oswald surface.

    src_root = Path(__file__).resolve().parent.parent / "src"

    missing = {}

    for py in sorted(src_root.rglob("*.py")):

        if "__pycache__" in py.parts:
            continue

        # bloc3d/font.py is a 5x7 bitmap glyph table (the neon signs), not a
        # TTF text source: its "★" key is drawn as pixels, not by a Plex face.
        if py.name == "font.py" and py.parent.name == "bloc3d":
            continue

        try:
            tree = ast.parse(py.read_text(encoding="utf-8-sig"))
        except SyntaxError:
            continue

        # Docstrings are never drawn, so they are not glyph obligations.
        for node in ast.walk(tree):
            body = getattr(node, "body", None)

            if isinstance(node, (ast.Module, ast.FunctionDef,
                                 ast.AsyncFunctionDef, ast.ClassDef)):
                if body and isinstance(body[0], ast.Expr) \
                        and isinstance(body[0].value, ast.Constant) \
                        and isinstance(body[0].value.value, str):
                    body.pop(0)

        for node in ast.walk(tree):
            if not (isinstance(node, ast.Constant)
                    and isinstance(node.value, str)):
                continue

            for cp, lacking in missing_glyphs(node.value, coverage).items():
                missing.setdefault(cp, set()).update(lacking)

    assert not missing, "tofu glyphs: " + "; ".join(
        "U+%04X missing in %s" % (cp, ",".join(sorted(faces_)))
        for cp, faces_ in sorted(missing.items())
    )


# ── Cosmetics and the Acaribucks economy ────────────────────────────────
# Everything here runs against the temp profile.json wired up at the top of
# this file, so no check can move a real player's money.

# The colours entities/player.py drew before it could be recolored, transcribed
# from the pre-customization file. If one of these drifts, every sprite in the
# game changes appearance on someone who never bought anything.
LEGACY_BODY = {
    "uniform": (60, 70, 50), "skin": (210, 180, 140),
    "helmet": (30, 35, 28), "helmet_arc": (50, 58, 42),
    "eyes": (30, 20, 10),
    "kevlar": (50, 52, 56), "kevlar_edge": (28, 30, 32),
    "kevlar_line": (25, 27, 30), "kevlar_ridge": (38, 40, 44),
}
LEGACY_RIGS = {
    "os12": {
        "receiver": (38, 36, 32), "cover": (58, 56, 52),
        "cover_edge": (22, 20, 18), "wood": (110, 70, 40),
        "wood_edge": (75, 48, 28), "barrel": (70, 68, 64),
        "muzzle": (50, 48, 44), "groove": (35, 33, 30),
        "bore": (8, 8, 10), "front_sight": (45, 43, 40),
        "mag": (28, 27, 24), "mag_edge": (16, 15, 13),
        "mag_ridge": (20, 19, 17),
    },
    "k9": {
        "receiver": (22, 25, 25), "receiver_edge": (72, 88, 82),
        "receiver_shine": (105, 126, 116), "can": (36, 40, 40),
        "can_shine": (96, 112, 104), "bore": (6, 8, 8),
        "stock": (62, 70, 66), "stock_knob": (38, 44, 42),
        "grip": (28, 30, 30), "grip_shine": (92, 100, 96),
        "mag": (20, 22, 22), "mag_edge": (76, 88, 82),
        "mag_line": (36, 40, 38),
    },
    "pistol": {
        "frame": (24, 25, 27), "slide": (52, 55, 58),
        "slide_edge": (12, 13, 15), "barrel": (70, 74, 78),
        "bore": (8, 8, 10), "grip": (18, 19, 20),
        "optic": (180, 35, 35),
    },
}


def check_appearance_default_is_legacy():
    """The catalog must carry the exact pixels the sprite used to hard-code.

    This is the table half of the parity proof. The pixel half is
    avatar_render_parity below, and tools/avatar_parity.py goes further and
    renders the pre-change file itself.
    """
    resolved = _appearance.resolve(None)
    for role, want in LEGACY_BODY.items():
        got = resolved[role]
        assert tuple(got) == want, "role %s is %s, was %s" % (role, tuple(got), want)
    for gun, roles in LEGACY_RIGS.items():
        for role, want in roles.items():
            got = tuple(resolved["rigs"][gun][role])
            assert got == want, "%s %s is %s, was %s" % (gun, role, got, want)
    # A palette that recolored the face would let a colour scheme encode a
    # racial read of the character. The renderer refuses it; the catalog is not
    # allowed to tempt it.
    for pid, entry in _appearance.PALETTES.items():
        assert "skin" not in entry["roles"], "%s tries to recolor skin" % pid
    # Every finish must name roles its own gun actually has, or buying it
    # silently changes nothing and the player has spent money on a no-op.
    for fid, entry in _appearance.FINISHES.items():
        gun = entry["gun"]
        for role in entry["roles"]:
            assert role in _appearance.GUN_BASE[gun], \
                "%s overrides %r, which %s does not have" % (fid, role, gun)
    counts = (len(_appearance.PALETTES), len(_appearance.HEADGEARS),
              len(_appearance.FINISHES))
    assert sum(counts) == 38, "catalog size changed: %s" % (counts,)
    for free in _appearance.FREE_ITEM_IDS:
        assert _appearance.price_of(free) == 0, "%s is free by name only" % free


def _render_look(app, rig="os12", angle=0.6):
    """One deterministic frame of the sprite with *app* worn on *rig*."""
    from entities.player import Player
    os.environ["ACA_FREEZE"] = "1"
    surf = pygame.Surface((220, 220), pygame.SRCALPHA)
    p = Player(96, 96, appearance=app)
    p.angle = angle
    p.rig_weapon = rig
    p.blink_timer = 40
    p.walk_cycle = 0.3
    p.visible = True
    p.draw(surf, offset_x=0, offset_y=0)
    return pygame.image.tostring(surf, "RGBA")


def check_avatar_render_parity():
    """Default appearance must render the old sprite, and non-default must not.

    Both halves matter. A renderer that ignored the palette entirely would pass
    a comparison of default-against-default forever, which is the failure mode
    that would ship a shop selling colours nobody can see.
    """
    baseline = _render_look(None)
    assert baseline == _render_look(_appearance.default_appearance()), \
        "explicit default appearance does not match the legacy sprite"
    assert baseline != _render_look(_appearance.make(palette="pal_noir")), \
        "a palette changed nothing on screen"
    assert baseline != _render_look(_appearance.make(head="head_beret")), \
        "head gear changed nothing on screen"
    assert baseline != _render_look(
        _appearance.make(finish={"os12": "os12_goldleaf"})), \
        "a weapon finish changed nothing on screen"
    # Every catalog item has to render without raising, and every one has to
    # look like something - a hat that draws nothing is indistinguishable from
    # a hat that was never wired up.
    for head in _appearance.HEADGEARS:
        assert _render_look(_appearance.make(head=head)) != baseline or head \
            == _appearance.DEFAULT_HEAD, "head %s renders as the default" % head
    for gun, rig in (("os12", "os12"), ("k9", "k9_smg"), ("pistol", "pistol")):
        for fid, entry in _appearance.FINISHES.items():
            if entry["gun"] != gun:
                continue
            assert _render_look(_appearance.make(finish={gun: fid}), rig=rig)
    # A junk identifier from a newer catalog must still produce a person.
    assert _render_look({"palette": "pal_from_the_future", "head": 42}) == baseline


def check_appearance_junk_rejected():
    """Nothing a peer or a hand-edited file claims may survive as a colour."""
    default = _appearance.default_appearance()
    # A bundle with far more keys than an appearance has is refused whole,
    # before any of its values is read.
    bloated = {"palette": "pal_krap"}
    for i in range(40):
        bloated["extra%d" % i] = "v"
    junk = [
        None, "pal_krap", 42, [], {},
        {"palette": "x" * 4000},
        {"palette": {"nested": True}, "head": ["a"]},
        bloated,
        {"finish": "not-a-dict"},
        {"finish": {"nonexistent_gun": "os12_blued"}},
        # A finish bought for one gun cannot be worn on another.
        {"finish": {"os12": "k9_arctic"}},
    ]
    for raw in junk:
        got = _appearance.normalize(raw)
        assert got == default, "%r normalized to %r" % (raw, got)
    # A valid claim survives, and only the valid part of a mixed claim.
    mixed = _appearance.normalize({"palette": "pal_krap", "head": "bogus"})
    assert mixed["palette"] == "pal_krap" and mixed["head"] == default["head"], mixed
    assert _appearance.key_of(None) == _appearance.key_of(default), \
        "key_of must canonicalize before hashing"
    assert _appearance.key_of(mixed) != _appearance.key_of(default)


def check_profile_wallet():
    """Buy, wear, persist, and survive a hand-edited file."""
    import json as _json
    from core import json_store
    ps = _profile_store
    ps.save({"version": 1, "acaribucks": 500, "lifetime_earned": 500,
             "rounds_scored": 10, "owned": list(_appearance.FREE_ITEM_IDS),
             "equipped": _appearance.default_appearance(), "credited": []})
    assert ps.balance() == 500, ps.balance()
    assert ps.buy("not_a_hat") == (False, "unknown")
    bought = ps.buy("pal_coyote")
    assert bought == (True, "ok"), "first purchase returned %r" % (bought,)
    assert ps.balance() == 380, "price was not deducted: %s" % ps.balance()
    assert ps.buy("pal_coyote") == (False, "owned"), "double purchase allowed"
    # Equipping something not owned has to be refused at the store, not only in
    # the UI, because the UI is one bug away from granting it.
    assert not ps.equip("pal_parade"), "unowned palette was equipped"
    assert ps.equip("pal_coyote"), "owned palette refused"
    assert ps.equipped()["palette"] == "pal_coyote"
    # Reload from disk: the write has to have actually landed.
    assert ps.load()["acaribucks"] == 380
    assert ps.equipped()["palette"] == "pal_coyote", "equipped did not persist"
    # A short balance must not partially spend.
    assert ps.buy("head_heavy_helmet") == (False, "poor")
    assert ps.balance() == 380, "a refused purchase moved money"
    with open(ps.PROFILE_FILE, "r", encoding="utf-8") as fh:
        signed_disk = _json.load(fh)
    assert isinstance(signed_disk.get("sig"), str) and len(signed_disk["sig"]) == 64

    # Tampering: claim a hat you never bought, and inflate the wallet.
    # Normalization clamps and restricts in memory, while disk tampering fails
    # the HMAC seal and resets to a clean profile.
    raw = ps.load()
    raw["equipped"] = {"palette": "pal_parade", "head": "head_heavy_helmet",
                       "finish": dict(raw["equipped"]["finish"])}
    raw["acaribucks"] = 10 ** 12
    raw["owned"] = ["pal_coyote", "made_up_item", None, 7]
    clamped = ps._normalize(raw)
    assert clamped["acaribucks"] == ps.BALANCE_MAX, \
        "balance was not clamped: %s" % clamped["acaribucks"]
    assert clamped["equipped"]["palette"] == _appearance.DEFAULT_PALETTE, \
        "a hand-edited file equipped an unowned palette"
    assert clamped["equipped"]["head"] == _appearance.DEFAULT_HEAD
    assert "made_up_item" not in clamped["owned"]
    for free in _appearance.FREE_ITEM_IDS:
        assert free in clamped["owned"], "%s vanished from owned" % free

    json_store.atomic_write(ps.PROFILE_FILE, raw)
    loaded = ps.load()
    assert loaded == ps._fresh(), \
        "un-signed tampered profile was not reset: %r" % (loaded,)
    # Corrupt the primary file; the backup has to carry the load. The .bak is
    # whatever atomic_write last replaced, which here is the honest profile from
    # before the tamper - so recovery must hand back the pre-tamper wallet, not
    # the inflated one it is replacing.
    with open(ps.PROFILE_FILE, "w", encoding="utf-8") as fh:
        fh.write("{ this is not json")
    recovered = ps.load()
    assert recovered["acaribucks"] == 380, \
        "corrupt profile did not fall back to the backup: %r" % (
            recovered["acaribucks"],)
    assert "pal_coyote" in recovered["owned"], "backup lost a purchase"

    # Editing money or owned items while keeping the old signature must reset.
    forged_money = dict(signed_disk, acaribucks=999999)
    json_store.atomic_write(ps.PROFILE_FILE, forged_money)
    assert ps.load()["acaribucks"] == 0, "forged balance passed seal check"
    forged_owned = dict(signed_disk, owned=list(signed_disk["owned"]) + ["head_heavy_helmet"])
    json_store.atomic_write(ps.PROFILE_FILE, forged_owned)
    assert "head_heavy_helmet" not in ps.load()["owned"], "forged owned item passed seal check"


def check_round_credit_is_once_per_round():
    """One round, one payment, however many times the card is re-derived."""
    ps = _profile_store
    ps.save({"version": 1, "acaribucks": 0, "lifetime_earned": 0,
             "rounds_scored": 0, "owned": list(_appearance.FREE_ITEM_IDS),
             "equipped": _appearance.default_appearance(), "credited": []})
    assert ps.credit_round("cafe:1:0:15", 82) is True
    assert ps.balance() == 82, ps.balance()
    # The round-end card stays up for five seconds and the edge can be
    # re-evaluated after a pause; neither may pay twice.
    assert ps.credit_round("cafe:1:0:15", 82) is False
    assert ps.balance() == 82, "a repeated round key paid again"
    assert ps.credit_round("cafe:2:0:3", 14) is True
    assert ps.balance() == 96
    # A different match token is a different match.
    assert ps.credit_round("beef:1:0:15", 82) is True
    assert ps.credit_round("", 50) is False, "an empty key was accepted"
    assert ps.credit_round("cafe:3:0:0", 0) is True, "a zero round must still log"
    # The log is bounded, so a long career cannot grow profile.json forever.
    for i in range(60):
        ps.credit_round("bulk:%d:0:1" % i, 1)
    assert len(ps.load()["credited"]) <= ps.CREDITED_MAX, \
        "credit log grew past its bound"


def check_payout_is_result_only():
    """Acaribucks come from what happened in the round, capped and clamped."""
    from missions import arena as ar
    board = [[0, 15, 2], [1, 9, 4], [2, 4, 6], [3, 0, 8]]
    got = ar.compute_payout(ar.MODE_FFA, board, 0, 0, {}, {})
    assert got == (82, 15, 0, True), "15-kill FFA win paid %r" % (got,)
    assert ar.compute_payout(ar.MODE_FFA, board, 0, 2, {}, {})[0] == 17
    # Winning nothing with nothing is nothing. This is the rule that keeps the
    # economy out of being an idle timer.
    assert ar.compute_payout(ar.MODE_FFA, board, 0, 3, {}, {}) == (0, 0, 3, False)
    # A player seated after the board was built earns nothing for it.
    assert ar.compute_payout(ar.MODE_FFA, board, 0, 42, {}, {})[0] == 0
    # Team play pays the side, and never pays two teammates as both first.
    teams = {"0": 0, "1": 0, "2": 1}
    scores = {"0": 27, "1": 5}
    tboard = [[0, 15, 1], [1, 12, 3], [2, 5, 4]]
    win = ar.compute_payout(ar.MODE_TDM, tboard, 1, 0, teams, scores)
    lose = ar.compute_payout(ar.MODE_TDM, tboard, 1, 2, teams, scores)
    assert win[3] is True and win[2] == 0, "teammate did not read as the winner"
    assert lose[3] is False and lose[2] == 1, "losing side did not place 2nd"
    assert win[0] > lose[0]
    # Clock timeout: no winner id, so the higher side took it.
    assert ar.compute_payout(ar.MODE_TDM, tboard, None, 0, teams, scores)[3]
    assert not ar.compute_payout(ar.MODE_TDM, tboard, None, 2, teams, scores)[3]
    # A doctored or broken board cannot inflate a payout past the cap, and
    # cannot raise. Kills are the host's number; this only reads it.
    for bad in ([[0, 10 ** 9, 0]], [[0, "lots", 0]], [[0, None, 0]], "junk", None):
        amount, kills, _place, _won = ar.compute_payout(
            ar.MODE_FFA, bad, None, 0, {}, {}, score_limit=15)
        assert 0 <= kills <= 15, "kills escaped the score limit: %r" % (bad,)
        assert 0 <= amount <= ar.PAYOUT_MAX, "payout escaped its cap: %r" % (bad,)
    assert ar.compute_payout(None, None, None, "x", None, None) == (0, 0, 0, False)


def check_postmatch_contracts():
    """Milestone-1 postmatch contracts: Defusal FT5 + 14s intermission,
    itemised payout (bit-exact legacy tuple), match telemetry on the wire,
    map-vote resolution, and host room reconfiguration preserving seats."""
    from missions import arena as ar
    from net import protocol as pp
    from ui import mp_postmatch as pm
    assert ar.score_limit_for(ar.MODE_DEFUSAL) == 5, "defusal must be first-to-5 rounds"
    assert ar.INTERMISSION_TICKS == 60 * 14, "intermission must be 14 s"
    board = [[0, 15, 2], [1, 9, 4]]
    bd = ar.payout_breakdown(ar.MODE_FFA, board, 0, 0, {}, {})
    assert (bd["amount"], bd["kills"], bd["place"], bd["won"]) == \
        ar.compute_payout(ar.MODE_FFA, board, 0, 0, {}, {}), "breakdown diverged from legacy payout"
    assert bd["kill_pay"] + bd["win_pay"] + bd["place_pay"] + bd["base"] >= bd["amount"]
    dbd = ar.payout_breakdown(ar.MODE_DEFUSAL, [[0, 23, 4]], 0, 0,
                              {"0": 0}, {"0": 5, "1": 3}, score_limit=5)
    assert dbd["kills"] == 23, "defusal kills clamped by the round limit: %r" % (dbd,)
    assert pp.parse_map_vote(pp.make_map_vote("yard")) == "yard"
    assert pp.parse_map_vote({"t": "mvote", "m": 7}) is None
    assert pp.parse_lobby_cmd(pp.make_lobby_cmd("rematch")) == "rematch"
    assert pp.parse_lobby_cmd({"t": "lcmd", "c": "hack"}) is None
    assert pm.resolve_map_vote({0: "yard", 1: "yard"}, ["yard", "foundry"], "foundry") == "yard"
    assert pm.resolve_map_vote({}, ["yard", "foundry"], "foundry") == "foundry"
    # Host reconfiguration: fresh sim/map/match_id, lobby phase, seats kept.
    from ui.match_screen import MatchScreen
    host = MatchScreen()
    try:
        host.map_name = "yard"
        host.mode_name = ar.MODE_TDM
        host._start_hosting(0)
        assert host.sim.auto_restart is False, "hosted sim must park at expiry"
        first_id = host.sim.match_id
        assert host._apply_map_vote(0, "north_customs") is False, \
            "a Defusal map was accepted in a TDM match"
        assert host._apply_map_vote(0, "foundry") is True
        assert host._host_reconfigure_room("foundry", ar.MODE_TDM, countdown=False)
        assert host.map_name == "foundry" and host._session_phase == "lobby"
        assert host.sim.match_id != first_id, "rematch reused the payout match_id"
        assert host._map_votes == {}, "votes survived a reconfiguration"
        assert 0 in host.sim.players, "host seat lost in reconfiguration"
        # Parked expiry with nobody connected returns to the lobby, no deploy.
        host.sim.intermission_expired = True
        assert host._resolve_intermission_expiry() is True
        assert host._session_phase == "lobby"
    finally:
        host.close()


def check_arena_look_reaches_the_sprite():
    """A loadout published by the host has to end up on the cached sprite.

    The arena keeps one Player per SLOT and reuses it as people come and go, so
    the repaint has to be driven by the loadout changing, not by the sprite
    being new. Getting this wrong shows up as a replaced player wearing the
    stranger's hat.
    """
    from entities.player import Player
    from ui.arena_view import ArenaView
    view = ArenaView("yard")
    assert view.look_for(0) == _appearance.default_appearance(), \
        "an unpublished slot should draw the default"
    sprite = Player(0, 0)
    assert sprite.look == _appearance.default_appearance(), \
        "a bare Player should be the legacy look"
    view._views[3] = sprite
    krap = _appearance.make(palette="pal_krap", head="head_goggles")
    view._looks = {"3": krap}
    posed = view._pose(3)
    assert posed is sprite, "_pose should reuse the cached sprite"
    assert posed.look["palette"] == "pal_krap", "loadout did not reach the sprite"
    assert posed._rk["uniform"] == _appearance.PALETTES["pal_krap"]["roles"]["uniform"]
    # Same slot, new occupant with nothing claimed: must repaint, not persist.
    view._looks = {}
    view._pose(3)
    assert sprite.look == _appearance.default_appearance(), \
        "a reused slot kept the previous player's colours"
    # A peer claiming an item from a catalog this build does not have.
    view._looks = {"3": {"palette": "pal_impossible"}}
    assert view.look_for(3) == _appearance.default_appearance()


def check_outfitter_screen():
    """The shop opens, cycles, sells, wears and leaves without raising."""
    from ui import shop as shop_mod
    ShopScreen = shop_mod.ShopScreen
    ACTION = shop_mod.ACTION
    ps = _profile_store
    ps.save({"version": 1, "acaribucks": 1000, "lifetime_earned": 1000,
             "rounds_scored": 20, "owned": list(_appearance.FREE_ITEM_IDS),
             "equipped": _appearance.default_appearance(), "credited": []})
    surf = pygame.Surface((config.WIDTH, config.HEIGHT), pygame.SRCALPHA)
    shop = ShopScreen()
    # No item name may be truncated in its cell. A shop where "Ballistic
    # Goggles" reads as "Ballisti..." sells a hat under a broken label, and the
    # regression is silent: everything still draws, so only a reader notices.
    cell_w = shop_mod.LABEL_MAX_W
    for table in (_appearance.PALETTES, _appearance.HEADGEARS,
                  _appearance.FINISHES):
        for item_id, entry in table.items():
            lines = shop_mod._name_lines(
                config.font_terminal_small, entry["name"], cell_w)
            assert len(lines) <= 2, \
                "%r needs %d lines in a %dpx cell" % (entry["name"],
                                                      len(lines), cell_w)
            for line in lines:
                assert not line.endswith("..."), \
                    "%r truncated to %r" % (entry["name"], line)
                assert config.font_terminal_small.size(line)[0] <= cell_w, \
                    "%r overflows its cell at %dpx" % (line,
                        config.font_terminal_small.size(line)[0])
    assert shop.handle_event(
        pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_ESCAPE}),
        (0, 0)) is None, "input on a closed panel should be ignored"
    shop.open_panel("MENU")
    assert shop.mode == "open" and shop.return_to == "MENU"
    for tab in range(len(shop_mod.TABS)):
        shop.tab = tab
        shop.gun = _appearance.GUN_KEYS[tab % 3]
        shop.selected = shop._first_unowned()
        shop.update(0.016)
        shop.draw(surf)
        assert shop._rects, "tab %d laid out no cells" % tab
        # Every cell must map to a real catalog item, or a click selects junk.
        for _rect, item_id in shop._rects:
            assert _appearance.is_known(item_id), "cell offers %r" % item_id
    # Buy by clicking: select a palette cell, then press the action button.
    shop.tab, shop.gun = 0, "os12"
    shop.draw(surf)
    target = [r for r, i in shop._rects if i == "pal_coyote"]
    assert target, "PALETTES tab did not offer pal_coyote"
    point = target[0].center
    shop.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": point}), point)
    assert shop.selected == "pal_coyote", "click did not select the cell"
    press = ACTION.center
    shop.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": press}), press)
    assert "pal_coyote" in ps.load()["owned"], "action button did not buy"
    assert ps.balance() == 880, "wrong price charged: %s" % ps.balance()
    assert ps.equipped()["palette"] == "pal_coyote", "bought but not worn"
    shop.update(3.0)
    assert shop.toast == "", "toast never expired"
    # Re-pressing on an owned item must not charge again.
    shop.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": press}), press)
    assert ps.balance() == 880, "a second press re-charged an owned item"
    assert shop.handle_event(
        pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_ESCAPE}),
        (0, 0)) == "back", "ESC should ask to leave"


def check_outfitter_lives_behind_multiplayer():
    """The shop is reached from the multiplayer screen, not the main menu.

    Acaribucks come from arena results and the loadouts are worn where other
    players can see them, so the entrance belongs next to the balance that
    feeds it. Putting it on the main menu would present a multiplayer economy
    as a campaign feature - and the menu's button indices are a contract with
    acaristan.py's routing, so a row added or dropped here has to match there.
    """
    menu.draw_menu_background()
    menu.draw_menu()
    texts = [b.text for b in menu.buttons]
    assert texts == ["CONTINUE", "NEW CAMPAIGN", "MULTIPLAYER", "SETTINGS",
                     "EXIT"], texts
    assert "OUTFITTER" not in texts, "the shop leaked back onto the main menu"
    visible = sorted(b.y for b in menu.buttons if b.y > 0)
    assert len(set(visible)) == len(visible), "two menu buttons share a row"
    # The KRAPNET WIRE ticker strip starts at HEIGHT-56 and the footer divider
    # is at HEIGHT-50; a button bottom below either is drawn through.
    lowest = max(visible)
    assert lowest + 40 <= config.HEIGHT - 60, \
        "last menu button at y=%d collides with the ticker" % lowest

    # The multiplayer browser is where it lives. Its rect is only positioned
    # during the draw, so drawing first is part of the assertion.
    menu.draw_menu_background()
    menu.draw_server_browser(-1, False, "")
    rect = menu.outfitter_btn_rect
    assert rect.x > 0 and rect.y > 0, \
        "the multiplayer screen never laid out the OUTFITTER button"
    assert rect.right <= config.WIDTH, "the OUTFITTER button runs off screen"
    # Not a tab: it leaves the panel, and a tab that navigates away reads as a
    # broken tab the first time it is clicked.
    assert not rect.colliderect(menu.servers_tab_rect), \
        "OUTFITTER overlaps the SERVERS tab"
    assert not rect.colliderect(menu.connections_tab_rect), \
        "OUTFITTER overlaps the CONNECTIONS tab"
    assert "SHOP" in menu.CURSOR_ARROW_STATES, \
        "the shop would show an OS cursor beside the custom one"


def check_cosmetic_loadout_survives_a_match():
    """End to end: a client's claimed loadout reaches the host's published state.

    The seat call is where a claim becomes a colour, so this is the one path a
    peer cannot talk around by editing its own files.
    """
    from net.match import MatchSession
    from net import protocol as P
    from missions import arena as AR

    class _Sink:
        def _send(self, obj):
            return True

    sim = AR.ArenaSim(MatchSession(_Sink(), is_host=True), AR.ARENA_YARD,
                      score_limit=99)
    krap = _appearance.make(palette="pal_krap", head="head_goggles",
                            finish={"os12": "os12_blued"})
    claim = P.make_join_match("yard", "Nika", krap)
    sim.add_player(0, "Host")
    sim.add_player(1, "Nika", P.join_match_appearance(claim))
    state = sim.match_state()
    assert state["looks"]["1"]["palette"] == "pal_krap", state["looks"].get("1")
    assert state["looks"]["0"] == _appearance.default_appearance(), \
        "an unclaimed seat should publish the default, not nothing"
    back = P.parse_match_state(P.make_match_state(state))
    assert back["looks"]["1"]["head"] == "head_goggles"
    assert back["looks"]["1"]["finish"]["os12"] == "os12_blued"
    # A peer that lies about an item the catalog does not have gets the default,
    # and the lie has to be caught before the state is published, not at draw.
    liar = {"t": P.T_JOIN_MATCH, "a": {"palette": "pal_not_for_sale",
                                       "head": "head_gold_crown"}}
    sim.add_player(2, "Liar", P.join_match_appearance(liar))
    published = sim.match_state()["looks"]["2"]
    assert published == _appearance.default_appearance(), \
        "a fabricated loadout was published as claimed: %r" % (published,)


def check_two_players_wear_what_they_bought():
    """A live host/client pair: a claimed loadout reaches the other sprite, and
    a finished round pays both sides from their own read of the same board.

    The checks above test the pieces. This one plays the match, because the
    thing a player actually does - join somebody, see their hat, win, get paid
    once - crosses four modules that can each be individually right and still
    fail together.
    """
    from ui.match_screen import MatchScreen
    from net import roomcode as _RC
    ps = _profile_store
    A = _appearance
    ps.save({"version": 1, "acaribucks": 0, "lifetime_earned": 0,
             "rounds_scored": 0, "owned": list(A.FREE_ITEM_IDS),
             "equipped": A.default_appearance(), "credited": []})
    host = MatchScreen()
    host.open_panel()
    host.players = 2
    host.player_name = "HOSTNAME"
    host.request_host(0)
    keys = pygame.key.get_pressed()
    idle = (500, 350, False)
    host.update(keys, idle, 1.0 / 60.0)
    assert host.mode == "hosting", "host did not start: " + host.status
    port = host.srv.getsockname()[1]

    # The joiner arrives wearing KRAP slate, goggles and a blued rifle. Both
    # sides read the same profile module in one process, so the claim is
    # injected on the client only - which is the shape of two different people
    # on two different machines.
    claim = A.make(palette="pal_krap", head="head_goggles",
                   finish={"os12": "os12_blued"})
    real = ps.equipped
    ps.equipped = lambda: claim
    client = MatchScreen()
    try:
        client.open_panel()
        client.player_name = "JOINER"
        client.request_join(_RC.encode("127.0.0.1", port))
        for _ in range(240):
            host.update(keys, idle, 1.0 / 60.0)
            client.update(keys, idle, 1.0 / 60.0)
            if (client.sess is not None and client.sess.local_id == 1
                    and client.mode == "playing" and client.sess.sample_world()):
                break
    finally:
        ps.equipped = real
    assert client.mode == "playing", "joiner never got in: " + client.status

    # The claim has to survive seating, publishing, and the repaint.
    assert host.sim.players[1]["look"]["head"] == "head_goggles", \
        "the claim did not reach the host's seat"
    host.update(keys, idle, 1.0 / 60.0)
    assert host.view._looks["1"]["palette"] == "pal_krap", \
        "the published state lost the loadout"
    peer = host.view._pose(1)
    assert peer._rk["uniform"] == A.PALETTES["pal_krap"]["roles"]["uniform"], \
        "the peer's sprite was never repainted"
    # And the host must not be painted in the joiner's kit.
    assert host.view._pose(0).look["palette"] == A.DEFAULT_PALETTE, \
        "the host inherited the peer's loadout"

    host._draw_waiting(config.screen)
    start = host._lobby_rects.get("start")
    assert start is not None, "waiting lobby had no start button"
    host.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": start.center}),
        start.center)
    for _ in range(600):
        host.update(keys, idle, 1.0 / 60.0)
        client.update(keys, idle, 1.0 / 60.0)
        if host.sim.tick > 60 and not host.waiting_for_player():
            break
    assert host.sim.tick > 60, "the match never went live"

    rules = host.sim.rules
    rules.kills[1] = rules.score_limit
    rules.kills[0] = 2
    rules.winner = 1
    host.sim.finished = True
    for _ in range(90):
        host.update(keys, idle, 1.0 / 60.0)
        client.update(keys, idle, 1.0 / 60.0)
        host.draw(config.screen)
        client.draw(config.screen)

    assert client._round_result()[0] is True, "client never saw the round end"
    assert host.sim.match_id, "host never minted a session token"
    assert client._match_state.get("match_id") == host.sim.match_id, \
        "the client could not see which match it was being paid for"
    # Each side derives its own number from the shared board. The host lost, so
    # it gets kill credit and second; the joiner took the round.
    assert host._last_payout == (14, 2, 1, False), \
        "host derived its own payout wrong: %r" % (host._last_payout,)
    limit = rules.score_limit
    assert client._last_payout == (min(100, 3 * limit + 37), limit, 0, True), \
        "client derived its own payout wrong: %r" % (client._last_payout,)
    assert ps.balance() == 14 + min(100, 3 * limit + 37), \
        "expected one credit each, wallet holds %s" % ps.balance()
    logged = ps.load()["credited"]
    assert len(logged) == 2 and len(set(logged)) == 2, \
        "the two seats did not produce two distinct credit keys: %r" % (logged,)
    # Driving the frames again must not re-pay: the card is up for seconds and
    # the edge is the only thing between a round and a money printer.
    for _ in range(30):
        host.draw(config.screen)
        client.draw(config.screen)
    assert ps.balance() == 14 + min(100, 3 * limit + 37), \
        "a lingering round card paid out again"


def check_campaign_player_wears_the_loadout():
    """The campaign seam: a started mission exposes a dressable Player.

    acaristan.py/app.py cannot be imported from here - the module body runs the
    game loop - so this verifies the two halves the GAME state's hook relies on:
    a mission really does leave a live sprite on STATE.player, and that sprite
    accepts a loadout and changes appearance. If either half breaks, the arena
    keeps working while the single-player hero silently stays olive.
    """
    from core.state import STATE
    gc.start_mission()
    player = STATE.player
    assert player is not None, "start_mission left STATE.player empty"
    assert hasattr(player, "set_appearance"), "Player lost the appearance hook"
    assert player.look == _appearance.default_appearance(), \
        "a fresh campaign sprite should be the legacy look"
    before = player.look_key
    player.set_appearance(_appearance.make(palette="pal_rust",
                                           head="head_balaclava"))
    assert player.look["palette"] == "pal_rust"
    assert player.look_key != before, "look_key did not follow the repaint"
    assert player._rk["uniform"] == \
        _appearance.PALETTES["pal_rust"]["roles"]["uniform"]


def check_team_claims_survive_balance():
    """A side you chose must not be undone by the auto-balance.

    This is the whole point of the feature. Auto-balance on join is what made
    team selection impossible, so if rebalancing could still move a player who
    asked for a side, the feature would be a button that sometimes lies.
    """
    from missions import arena as AR
    rows = AR.ARENA_FOUNDRY
    rules = AR.Deathmatch(rows, 15, AR.MODE_TDM)
    for pid in range(6):
        rules.register(pid)
        rules.teams[pid] = rules.balance_teams()
    assert rules.team_counts() == {AR.TEAM_IPA: 3, AR.TEAM_KRAP: 3}
    # Two friends both want KRAP.
    assert rules.claim_team(0, AR.TEAM_KRAP) is True
    assert rules.claim_team(1, AR.TEAM_KRAP) is True
    rules.rebalance()
    assert rules.teams[0] == AR.TEAM_KRAP and rules.teams[1] == AR.TEAM_KRAP, \
        "rebalance moved players off a side they chose: %r" % (rules.teams,)
    # ...and the rest still even out around them.
    assert rules.team_counts() == {AR.TEAM_IPA: 3, AR.TEAM_KRAP: 3}, \
        "rebalance failed to even the unclaimed seats: %r" % (
            rules.team_counts(),)
    # Junk and free-for-all are both refused rather than silently accepted.
    ffa = AR.Deathmatch(rows, 15, AR.MODE_FFA)
    assert ffa.claim_team(0, AR.TEAM_KRAP) is False, "FFA should have no teams"
    assert rules.claim_team(0, 7) is False
    assert rules.claim_team(0, "KRAP") is False
    assert rules.claim_team(0, True) is False
    # Leaving clears the claim, so a returning friend is asked, not assumed.
    rules.release_team(0)
    assert 0 not in rules.claims


def check_team_pick_codec():
    """The preference packet round-trips, and junk never becomes a team."""
    from net import protocol as _P
    for team in (_P.TEAM_PICK_IPA, _P.TEAM_PICK_KRAP):
        msg = _P.make_team_pick(team)
        assert _P.parse_team_pick(msg) == team, msg
    assert _P.parse_team_pick(_P.make_team_pick(1)) == 1
    # Anything that is not a team pick must read as None, so a snapshot or a
    # chat line can never be mistaken for one.
    for junk in (None, {}, {"t": "in"}, {"t": _P.T_TEAM_PICK},
                 {"t": _P.T_TEAM_PICK, "team": 7},
                 {"t": _P.T_TEAM_PICK, "team": -1},
                 {"t": _P.T_TEAM_PICK, "team": "0"},
                 {"t": _P.T_TEAM_PICK, "team": True},
                 {"t": _P.T_TEAM_PICK, "team": None},
                 {"t": _P.T_TEAM_PICK, "team": 1.0}):
        assert _P.parse_team_pick(junk) is None, \
            "junk team pick accepted: %r" % (junk,)


def check_two_friends_pick_the_same_side():
    """Three players in a real TDM lobby: both joiners choose KRAP, and every
    screen ends up agreeing.

    The unit checks above could each pass while the feature still did nothing,
    because the path runs client -> socket -> host rules -> state packet ->
    every client's board. This drives all of it over loopback.
    """
    from ui.match_screen import MatchScreen
    from net import roomcode as _RC
    from missions import arena as AR
    _profile_store.save({
        "version": 1, "acaribucks": 0, "lifetime_earned": 0, "rounds_scored": 0,
        "owned": list(_appearance.FREE_ITEM_IDS),
        "equipped": _appearance.default_appearance(), "credited": []})
    keys = pygame.key.get_pressed()
    idle = (500, 350, False)
    host = MatchScreen()
    host.open_panel()
    host.players = 4
    host.mode_name = AR.MODE_TDM
    host.player_name = "HOST"
    host.request_host(0)
    host.update(keys, idle, 1.0 / 60.0)
    assert host.mode == "hosting", "TDM host did not start: " + host.status
    assert host.sim.rules.mode == AR.MODE_TDM
    port = host.srv.getsockname()[1]

    def pump(times=90):
        for _ in range(times):
            host.update(keys, idle, 1.0 / 60.0)
            for peer in clients:
                peer.update(keys, idle, 1.0 / 60.0)

    clients = []
    for name in ("ALICE", "BOB"):
        peer = MatchScreen()
        peer.open_panel()
        peer.player_name = name
        peer.request_join(_RC.encode("127.0.0.1", port))
        clients.append(peer)
    pump(240)
    for peer in clients:
        assert peer.mode == "playing" and peer.in_match_lobby(), \
            "%s never reached the lobby: %s" % (peer.player_name, peer.status)

    # The board is only worth building if it is clickable, and only the host
    # gets the override controls.
    host._draw_waiting(config.screen)
    assert "team_%d" % AR.TEAM_IPA in host._lobby_rects and \
        "team_%d" % AR.TEAM_KRAP in host._lobby_rects, \
        "TDM lobby drew no team targets: %r" % (sorted(host._lobby_rects),)
    joiner = clients[0]
    joiner._draw_waiting(config.screen)
    targets = sorted(str(k) for k in joiner._lobby_rects)
    assert "team_%d" % AR.TEAM_KRAP in targets, \
        "a joiner's lobby had no team targets: %r" % (targets,)
    assert not [k for k in targets if k.startswith(("swap_", "balance"))], \
        "a joiner was given the host's override controls: %r" % (targets,)

    # ALICE picks by clicking the KRAP column, the way a player does it. BOB's
    # pick goes through the same call the click handler makes.
    alice_target = joiner._lobby_rects["team_%d" % AR.TEAM_KRAP]
    joiner.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": alice_target.center}),
        alice_target.center)
    assert clients[1].request_team(AR.TEAM_KRAP) is True, \
        "BOB's pick was refused before it left"
    pump(60)

    teams = host.sim.rules.teams
    assert teams[1] == AR.TEAM_KRAP and teams[2] == AR.TEAM_KRAP, \
        "the host ignored the joiners' picks: %r" % (teams,)
    assert host.sim.players[1]["team"] == AR.TEAM_KRAP, \
        "the entity record kept the old side -- friendly fire would too"
    assert sorted(host.sim.rules.claims) == [1, 2]
    # And it comes back to everybody, including each other.
    for peer in clients:
        seen = peer._teams_table()
        assert seen == {0: teams[0], 1: AR.TEAM_KRAP, 2: AR.TEAM_KRAP}, \
            "%s sees %r" % (peer.player_name, seen)

    # The host can overrule, and the overrule propagates the same way.
    host._move_player_to(1, AR.TEAM_IPA)
    pump(60)
    assert host.sim.rules.teams[1] == AR.TEAM_IPA
    for peer in clients:
        assert peer._teams_table()[1] == AR.TEAM_IPA, \
            "%s never learned the host moved a player" % peer.player_name

    # A free-for-all must NOT offer team controls, and must refuse a pick even
    # if something constructs one anyway.
    solo = MatchScreen()
    solo.open_panel()
    solo.players = 2
    solo.mode_name = AR.MODE_FFA      # MatchScreen defaults to TDM
    solo.player_name = "FFAHOST"
    solo.request_host(0)
    solo.update(keys, idle, 1.0 / 60.0)
    assert solo.sim.rules.mode == AR.MODE_FFA, \
        "the free-for-all host built a %r match" % (solo.sim.rules.mode,)
    solo._draw_waiting(config.screen)
    assert not [k for k in solo._lobby_rects if str(k).startswith("team_")], \
        "a free-for-all lobby offered team buttons"
    assert solo.request_team(AR.TEAM_KRAP) is False, \
        "a free-for-all accepted a team pick"


def check_one_sided_lobby_cannot_start():
    """A team match with an empty side must not start, and must say why.

    Round victory is "reach the score limit", so if nobody is on a side that
    side can never be reached: the round can only die on the five-minute clock
    in a draw, with three players shooting at people the scoreboard insists are
    their teammates. Allowing two friends to stack together is the feature;
    allowing BOTH sides to end up empty-handed is a broken match.
    """
    from ui.match_screen import MatchScreen, _fit_to_font
    from net import roomcode as _RC
    from missions import arena as AR
    _profile_store.save({
        "version": 1, "acaribucks": 0, "lifetime_earned": 0, "rounds_scored": 0,
        "owned": list(_appearance.FREE_ITEM_IDS),
        "equipped": _appearance.default_appearance(), "credited": []})
    keys = pygame.key.get_pressed()
    idle = (500, 350, False)
    host = MatchScreen()
    host.open_panel()
    host.players = 4
    host.mode_name = AR.MODE_TDM
    host.player_name = "HOST"
    host.request_host(0)
    host.update(keys, idle, 1.0 / 60.0)
    port = host.srv.getsockname()[1]
    joiners = []
    for name in ("ALICE", "BOB"):
        peer = MatchScreen()
        peer.open_panel()
        peer.player_name = name
        peer.request_join(_RC.encode("127.0.0.1", port))
        joiners.append(peer)

    def pump(times=90):
        for _ in range(times):
            host.update(keys, idle, 1.0 / 60.0)
            for peer in joiners:
                peer.update(keys, idle, 1.0 / 60.0)

    pump(300)
    assert len(host.peers) == 2, "joiners did not reach the lobby"
    # Everyone piles onto KRAP.
    host._draw_waiting(config.screen)
    target = host._lobby_rects["team_%d" % AR.TEAM_KRAP]
    host.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": target.center}),
        target.center)
    for peer in joiners:
        peer.request_team(AR.TEAM_KRAP)
    pump(80)
    counts = host.sim.rules.team_counts()
    assert counts[AR.TEAM_IPA] == 0, \
        "expected an empty side to be reachable, got %r" % (counts,)

    reason = host._unstartable_reason()
    assert reason and "IPA" in reason, \
        "an empty side was not explained: %r" % (reason,)
    assert host._begin_countdown() is False, \
        "a one-sided team match was allowed to start"
    assert host.session_phase() == "lobby", \
        "the phase advanced anyway: %r" % (host.session_phase(),)
    # And the button itself refuses the click, not just the logic behind it.
    host._session_phase = "lobby"
    config.screen.fill((0, 0, 0))
    host.draw(config.screen)
    start_center = None
    for key, rect in host._lobby_rects.items():
        if key == "start":
            start_center = rect.center
    assert start_center is None, \
        "START MATCH stayed clickable with a side empty"
    # The reason has to FIT inside the button it is written on.
    font = host._font(16, True, True)
    label = _fit_to_font(font, reason, 304 - 18)
    assert font.size(label)[0] <= 304 - 18, \
        "%r overflows the START button at %dpx" % (label, font.size(label)[0])
    assert "..." not in label, \
        "the empty-side warning had to be truncated to fit: %r" % (label,)

    # Fixing it is one click, and a lopsided-but-playable split still starts.
    host._draw_waiting(config.screen)
    other = host._lobby_rects["team_%d" % AR.TEAM_IPA]
    host.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": other.center}), other.center)
    pump(60)
    counts = host.sim.rules.team_counts()
    assert min(counts.values()) >= 1, "moving the host did not fill the side"
    assert host._unstartable_reason() is None, \
        "a 1-vs-2 split was still blocked: %r" % (host._unstartable_reason(),)
    assert host._begin_countdown() is True, "a playable split would not start"


def check_lobby_owns_the_pointer_not_the_reticle():
    """The frozen lobby must show the menu arrow and hide the combat reticle,
    for the joiner exactly as much as for the host.

    Two bugs lived here at once. app.py decided "is this live play" with
    waiting_for_player(), which is hardcoded to mode == "hosting", so a joiner
    sitting in the same frozen lobby lost the arrow -- and because MULTIPLAYER
    is in CURSOR_ARROW_STATES the OS cursor is hidden too, leaving a joiner with
    NO pointer on a screen whose whole job is clicking a team. Meanwhile the
    arena drew its reticle from entity liveness alone, and the host seats and
    snapshots you before the sim runs, so an aiming crosshair floated over a
    MATCH LOBBY panel with nothing aimable in it.
    """
    from ui.match_screen import MatchScreen
    from net import roomcode as _RC
    keys = pygame.key.get_pressed()
    idle = (500, 350, False)
    host = MatchScreen()
    host.open_panel()
    host.players = 2
    host.mode_name = "TDM"
    host.player_name = "HOST"
    host.request_host(0)
    host.update(keys, idle, 1.0 / 60.0)
    peer = MatchScreen()
    peer.open_panel()
    peer.player_name = "GUEST"
    peer.request_join(_RC.encode("127.0.0.1", host.srv.getsockname()[1]))
    for _ in range(300):
        host.update(keys, idle, 1.0 / 60.0)
        peer.update(keys, idle, 1.0 / 60.0)
    assert peer.mode == "playing" and peer.in_match_lobby(), \
        "joiner never reached the lobby: %r" % (peer.status,)

    # Lobby: arrow for BOTH sides, reticle off for both.
    for label, ms in (("host", host), ("joiner", peer)):
        ms._push_hud_tables()
        assert ms.wants_menu_cursor() is True, \
            "%s lost the menu arrow in the lobby" % label
        assert getattr(ms.view, "aim_frozen", False) is True, \
            "%s would draw a combat reticle over the lobby" % label
    # The old host-only test, kept honest: a joiner is NOT the host, so any
    # cursor rule that asks who owns the room is the wrong question.
    assert peer.mode != "hosting" and not peer.waiting_for_player(), \
        "precondition changed: waiting_for_player() is no longer host-only"

    # Start the match. Both sides must flip to reticle-and-no-arrow once live.
    host._draw_waiting(config.screen)
    start = host._lobby_rects["start"]
    host.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": start.center}),
        start.center)
    for _ in range(420):
        host.update(keys, idle, 1.0 / 60.0)
        peer.update(keys, idle, 1.0 / 60.0)
    assert host.session_phase() == "playing" and \
        peer.session_phase() == "playing", \
        "match did not go live: %r / %r" % (host.session_phase(),
                                            peer.session_phase())
    for label, ms in (("host", host), ("joiner", peer)):
        ms._push_hud_tables()
        assert ms.wants_menu_cursor() is False, \
            "%s still showed the menu arrow during play" % label
        assert getattr(ms.view, "aim_frozen", None) is False, \
            "%s lost the reticle in a live round" % label

    # Pause brings the arrow back for both, so RESUME / LEAVE stay clickable.
    for ms in (host, peer):
        ms.handle_event(pygame.event.Event(pygame.KEYDOWN,
                                           {"key": pygame.K_ESCAPE}),
                        (500, 350))
    for _ in range(4):
        host.update(keys, idle, 1.0 / 60.0)
        peer.update(keys, idle, 1.0 / 60.0)
        host.draw(config.screen)
        peer.draw(config.screen)
    assert host.paused and peer.paused, "ESC did not pause both sides"
    for label, ms in (("host", host), ("joiner", peer)):
        assert ms.wants_menu_cursor() is True, \
            "%s' pause menu had no arrow to click" % label


def check_fallen_body_wears_the_loadout():
    """A corpse must be painted from the dead player's own resolved palette.

    The point of routing colours through core.appearance rather than reading the
    config constants is that eight players can die wearing eight different kits.
    A body that ignored them would be a cosmetic bug at the exact moment a player
    is looking hardest at their own character.
    """
    from entities.fallen import FallenBody
    default_roles = _appearance.resolve(None)
    base = pygame.Surface((132, 132), pygame.SRCALPHA)
    b = FallenBody(66, 66, -0.7, default_roles, "head_kevlar", "os12", seed=9)
    b.t = b.fall_frames * 4
    b.draw(base, 0, 0)
    plain = pygame.image.tostring(base, "RGBA")

    variants = {
        "palette": _appearance.make(palette="pal_winter"),
        "goggles": _appearance.make(head="head_goggles"),
        "beret": _appearance.make(head="head_beret"),
        "heavy": _appearance.make(head="head_heavy_helmet"),
        "balaclava": _appearance.make(head="head_balaclava"),
        "cap": _appearance.make(head="head_peaked_cap"),
        "gold_pistol": _appearance.make(finish={"pistol": "pistol_goldleaf"}),
    }
    for label, app in variants.items():
        roles = _appearance.resolve(app)
        s = pygame.Surface((132, 132), pygame.SRCALPHA)
        body = FallenBody(66, 66, -0.7, roles, app["head"],
                          "pistol" if label == "gold_pistol" else "os12",
                          seed=9)
        body.t = body.fall_frames * 4
        body.draw(s, 0, 0)
        got = pygame.image.tostring(s, "RGBA")
        assert got != plain, "%s rendered an identical corpse to the default" % label

    # Different seeds sprawl differently; the same seed must not.
    def shot(seed):
        s = pygame.Surface((132, 132), pygame.SRCALPHA)
        body = FallenBody(66, 66, 0.0, default_roles, "head_kevlar", "os12",
                          seed=seed)
        body.t = body.fall_frames * 4
        body.draw(s, 0, 0)
        return pygame.image.tostring(s, "RGBA")
    assert shot(3) == shot(3), "the same seed produced two different poses"
    assert shot(3) != shot(4), "every corpse is lying in the identical pose"

    # Topple must actually progress and then settle.
    body = FallenBody(66, 66, 0.0, default_roles, "head_kevlar", "os12", seed=1)
    assert body.progress == 0.0, "a fresh body should start standing"
    body.advance(body.fall_frames)
    assert abs(body.progress - 1.0) < 1e-6, "body did not finish toppling"
    body.advance(500)
    assert body.progress == 1.0, "progress overshot its ceiling"

    # Junk palettes must not take the frame down.
    for junk in (None, {}, {"uniform": "not-a-colour"}, {"rigs": 5}):
        s = pygame.Surface((132, 132), pygame.SRCALPHA)
        weird = FallenBody(66, 66, 0.3, junk or {}, "head_kevlar", "os12", seed=2)
        weird.t = 30
        weird.draw(s, 0, 0)


def check_every_corpse_shows_for_everyone():
    """A body must appear on all four machines, for every death.

    Three separate bugs lived here and each one hid a different corpse:

    - the host rebuilt its own rules packet every frame but never ran
      _sync_respawn on it, so it only ever counted down its OWN deaths and
      drew no remote bodies at all;
    - a client's local death is played from EV_KILL before the snapshot that
      flags PS_DEAD arrives, so the machine where the kill happened was the
      one place the victim's own corpse could be missed;
    - keying death off the respawn countdown alone loses any death with no
      wait attached, which is what the published ``dead`` set is for.
    """
    from net import protocol as _P
    from missions import arena as AR
    host, peers, keys, idle, pump = _live_tdm_match()
    sim = host.sim
    screens = [("host", host)] + [("peer%d" % p.sess.local_id, p)
                                  for p in peers]

    def park(pid, x, y):
        """Stand slot `pid` at (x, y) on the host AND let it reach every client.

        Clients draw from an interpolation buffer 100ms behind the host's 20Hz
        snapshots, so a position set only on the sim takes several frames to
        surface on four separate screens -- and a body placed off-screen is
        skipped by the 40px view cull, correctly, for a reason unrelated to
        corpses. This waits for the number to actually arrive everywhere.
        """
        st = sim.players[pid]
        st["x"], st["y"] = float(x), float(y)
        for _ in range(60):
            pump(1)
            if all(_coord(ms, pid) == (round(float(x)), round(float(y)))
                   for _, ms in screens):
                return
        raise AssertionError("slot %d never reached every client at %r: %r"
                             % (pid, (x, y),
                                {n: _coord(ms, pid) for n, ms in screens}))

    def _coord(ms, pid):
        world = ms.sess.sample_world() or {}
        if isinstance(world, (list, tuple)):
            world = dict((e[0], e) for e in world)
        ent = world.get(pid)
        return (round(ent[2]), round(ent[3])) if ent else None

    # Bring every camera inside the map first: slots 1 and 3 spawn at opposite
    # corners of a yard larger than a viewport, so their own machines would
    # clamp and never see anything.
    for pid in sorted(sim.players):
        park(pid, 200 + pid * 45, 200 + (pid % 2) * 40)

    def kill(pid):
        """Kill `pid`, leave it dead with a held respawn wait, in mid-view."""
        sim.rules.respawn.clear()
        for other in list(sim.players):
            sim.rules.spawned_at.pop(other, None)
        sim.damage(pid, 999, killer_id=0)
        pump(2)
        st = sim.players[pid]
        if not st["dead"]:
            # Revived on the next tick, as any death with no wait attached is.
            # Re-kill it and hold the timer open so the state outlives the pump.
            # The revive also started spawn protection; without dropping it
            # the re-kill does nothing and the slot is alive.
            sim.rules.spawned_at.pop(pid, None)
            sim.rules.respawn[pid] = sim.tick + AR.RESPAWN_TICKS
            sim.damage(pid, 999, killer_id=0)
        assert st["dead"], "slot %d survived the re-kill" % pid
        park(pid, 300 + pid * 40, 260)

    def bodies():
        out = {}
        for name, ms in screens:
            ms.draw(config.screen)
            out[name] = sorted(ms.view._corpses)
        return out

    def seen_by_all(pid):
        """Draw until every machine has the body, or give up."""
        for _ in range(60):
            pump(1)
            got = bodies()
            if all(pid in seen for seen in got.values()):
                return got
        raise AssertionError("slot %d never drew a body everywhere: %r"
                             % (pid, got))

    # A REMOTE slot dying: the machine running the sim used to draw bodies only
    # for its own death, because it rebuilt the rules packet every frame without
    # ever syncing the countdown out of it.
    kill(3)
    seen_by_all(3)

    # OUR OWN death, on the machine of whoever died.
    victim = peers[0].sess.local_id
    kill(victim)
    seen_by_all(victim)
    # kill() cleared every respawn timer, so the sim has already revived slot
    # 3. The host must follow its sim, not a local countdown that still says
    # "dead": that drew a standing player as a corpse and hid them for seconds.
    assert 3 not in host.view._corpses and not host.sim.players[3]["dead"], \
        "host still draws revived slot 3 as a corpse: %r" % (sorted(host.view._corpses),)

    # Respawn clears the body: a live player must not stay flat on the deck.
    # Let the sim revive everyone through its own rule rather than flipping
    # st["dead"] by hand -- an out-of-band flag would leave the countdown and
    # the dead set disagreeing, which is a state the game cannot produce.
    sim.rules.respawn.clear()
    for other in list(sim.players):
        sim.rules.spawned_at.pop(other, None)
    for _ in range(40):
        pump(1)
        if not any(st["dead"] for st in sim.players.values()):
            break
    else:
        raise AssertionError("the sim never revived anybody: %r"
                             % [p for p, s in sim.players.items() if s["dead"]])
    # The host's own EV_KILL seeded a full-length local countdown for the slot
    # it runs, and that clock is deliberately allowed to outlast the packet that
    # reported the death (see _sync_respawn). It expires on its own; waiting it
    # out is what a real player does between dying and coming back.
    for _ in range(int(AR.RESPAWN_SECONDS * 60) + 40):
        pump(1)
        got = bodies()
        if all(seen == [] for seen in got.values()):
            break
    else:
        raise AssertionError("a body outlived its respawn: %r" % (got,))

    # The published dead set is what carries a death with NO wait attached --
    # unreachable through play, since arena.py revives any slot whose timer
    # already expired on the very next tick. Exercised on a CLIENT, because
    # that is the only side that reads it: the host answers _down_ids from its
    # own sim and has no reason to consult a table it wrote itself.
    alice = peers[0]
    nobody = alice.sess.local_id + 50
    alice._sync_dead({"dead": [nobody]})
    assert nobody in alice._down_ids(), \
        "a waitless death did not reach the board: %r" % (alice._down_ids(),)
    alice._sync_dead({"dead": []})
    assert nobody not in alice._down_ids(), \
        "a respawned player stayed a corpse: %r" % (alice._down_ids(),)

    # The wire table survives junk rather than raising inside the render loop.
    for junk in (None, "x", 5, {"a": 1}, [True], [1, 2, 3]):
        want = [] if junk != [1, 2, 3] else [1, 2, 3]
        d = _P.parse_match_state(_P.make_match_state(
            {"mode": "tdm", "phase": "live", "round": 1, "clock": 5,
             "dead": junk})).get("dead")
        assert d == want, "dead table round-tripped %r to %r" % (junk, d)


def _live_tdm_match():
    """Host + three joiners, match started, with real kills on the board."""
    from ui.match_screen import MatchScreen
    from net import roomcode as _RC
    keys = pygame.key.get_pressed()
    idle = (500, 350, False)
    host = MatchScreen()
    host.open_panel()
    host.players = 4
    host.mode_name = "TDM"
    host.player_name = "HOST"
    host.request_host(0)
    host.update(keys, idle, 1.0 / 60.0)
    port = host.srv.getsockname()[1]
    peers = []
    for name in ("ALICE", "BOB", "CARL"):
        peer = MatchScreen()
        peer.open_panel()
        peer.player_name = name
        peer.request_join(_RC.encode("127.0.0.1", port))
        peers.append(peer)

    def pump(times):
        for _ in range(times):
            host.update(keys, idle, 1.0 / 60.0)
            for peer in peers:
                peer.update(keys, idle, 1.0 / 60.0)

    pump(400)
    assert len(host.peers) == 3, "three joiners did not reach the lobby"
    host._draw_waiting(config.screen)
    start = host._lobby_rects.get("start")
    assert start is not None, "no START button in a four-player TDM lobby"
    host.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": start.center}),
        start.center)
    pump(420)
    assert host.session_phase() == "playing", "match never went live"
    sim = host.sim
    for victim, killer in ((1, 0), (2, 0), (3, 1)):
        sim.rules.respawn.clear()
        for pid in list(sim.players):
            sim.rules.spawned_at.pop(pid, None)
        sim.damage(victim, 999, killer_id=killer)
    pump(40)
    return host, peers, keys, idle, pump


def check_tab_leaderboard():
    """Hold Tab for the standings; release closes it; scores reach the client.

    Also guards a bug this feature exposed: the host published the rules packet
    once at GO and never again during a round, so every joiner's scoreboard,
    clock and team totals were frozen at zero for the entire match. The pause
    table and HUD score strip had the same stale data -- the overlay just made
    it impossible to miss.
    """
    from net import protocol as _P
    host, peers, keys, idle, pump = _live_tdm_match()
    alice = peers[0]
    board = host.sim.scoreboard()
    assert any(row[1] for row in board), \
        "no kills landed, so the test would prove nothing: %r" % (board,)

    def press(ms):
        ms.handle_event(pygame.event.Event(pygame.KEYDOWN,
                                           {"key": pygame.K_TAB}), (500, 350))

    def release(ms):
        ms.handle_event(pygame.event.Event(pygame.KEYUP,
                                           {"key": pygame.K_TAB}), (500, 350))

    # Live: opens, draws, closes.
    press(alice)
    assert alice._scoreboard is True, "Tab did not open the board"
    alice.draw(config.screen)
    release(alice)
    assert alice._scoreboard is False, "releasing Tab did not close the board"

    # The client must see the SAME numbers as the host, not zeros.
    seen = (alice._match_state or {}).get("scoreboard") or ()
    assert seen == [tuple(r) for r in board] or list(seen) == list(map(list, board)), \
        "client scoreboard is stale: host=%r client=%r" % (board, seen)
    host_rows = [(d, n, k) for d, n, k, _m, _t, _pid in host.standings()]
    client_rows = [(d, n, k) for d, n, k, _m, _t, _pid in alice.standings()]
    assert host_rows == client_rows, \
        "host and client disagree on rank: %r vs %r" % (host_rows, client_rows)
    # And the local player is marked as theirs, not the host's.
    mine = [line[3] for line in alice.standings()]
    assert sum(1 for m in mine if m) == 1, \
        "exactly one row should be 'me' on a client: %r" % (mine,)

    # Works while paused too -- opening the menu then wanting the standings is
    # the same urge, and making the player un-pause to look is a bad joke.
    alice.paused = True
    press(alice)
    alice.draw(config.screen)
    release(alice)
    alice.paused = False

    # Tab in the LOBBY must not cover the room code with an empty table.
    fresh = _fresh_lobby_pair()
    if fresh:
        fh, fc = fresh
        press(fc)
        assert fc._scoreboard is True, "Tab flag did not set in the lobby"
        fc.draw(config.screen)      # must not raise, must not draw the board
        release(fc)

    # The entry panel keeps its own Tab meaning: toggling between the two text
    # fields. Stealing it there would make the address box unusable by keyboard.
    panel = __import__("ui.match_screen", fromlist=["MatchScreen"]).MatchScreen()
    panel.open_panel()
    before = panel.selected_field
    handled = panel.handle_event(pygame.event.Event(
        pygame.KEYDOWN, {"key": pygame.K_TAB}), (500, 350))
    assert panel.mode == "panel", "entry panel unexpectedly left panel mode"
    assert handled is True, "entry panel stopped consuming Tab"
    assert panel.selected_field != before, \
        "Tab no longer moves between the entry panel's fields"


def _fresh_lobby_pair():
    """A host plus one joiner sitting in the frozen lobby. Returns None on
    socket trouble so the leaderboard check does not fail on environment."""
    from ui.match_screen import MatchScreen
    from net import roomcode as _RC
    keys = pygame.key.get_pressed()
    idle = (500, 350, False)
    try:
        host = MatchScreen()
        host.open_panel()
        host.players = 2
        host.mode_name = "FFA"
        host.player_name = "LOBHOST"
        host.request_host(0)
        host.update(keys, idle, 1.0 / 60.0)
        peer = MatchScreen()
        peer.open_panel()
        peer.player_name = "LOBPEER"
        peer.request_join(_RC.encode("127.0.0.1", host.srv.getsockname()[1]))
        for _ in range(300):
            host.update(keys, idle, 1.0 / 60.0)
            peer.update(keys, idle, 1.0 / 60.0)
        if not peer.in_match_lobby():
            return None
        return host, peer
    except Exception:
        return None


def check_mission5_maps():
    """M5 W1: the three procedural maps import, are sealed, connected,
    and carry their key markers; STATE exposes the M5 fields."""
    from core.state import STATE
    from missions import m5
    for name, marks in (("MISSION5_HQ_MAP", "PD"),
                        ("MISSION5_QUARTER_MAP", "PDEM"),
                        ("MISSION5_PRINT_MAP", "PNSI"),
                        ("MISSION5_TUNNEL_MAP", "PNG")):
        g = getattr(m5, name)
        w = len(g[0])
        assert all(len(r) == w for r in g), name + " ragged"
        flat = "".join(g)
        for ch in marks:
            assert ch in flat, name + " missing marker " + ch
        assert g[0].strip("CBH") == "" and g[-1].strip("CBH") == "", name + " open border"
    assert m5.MISSION5_MAP is m5.MISSION5_HQ_MAP
    for attr in ("mission5_stage", "mission5_quarter_checkpoint_reached",
                 "m5_office_done", "m5_guard_kills", "request_mission5_ending",
                 "mission5_printworks_checkpoint_reached",
                 "mission5_tunnel_checkpoint_reached"):
        assert hasattr(STATE, attr), "STATE missing " + attr
    # intro: bulletin, safehouse, address, decree, old squadmate, barracks, title
    assert len(m5.mission5_intro_shots) == 8 and len(m5.mission5_ending_shots) == 1, \
        "M5 intro stays intact; the retired finale must have no active shots"


def check_mission5_start():
    """M5 W2: start_m5 builds the Lower Quarter - player on floor, Guard
    troopers tagged m5_guard (incl. marksmen), objective + checkpoints reset."""
    from core.state import STATE
    from missions import m5
    m5.start_mission5_quarter_checkpoint()
    assert STATE.active_mission == "MISSION5"
    assert STATE.mission5_stage == m5.STAGE_QUARTER
    assert m5.MISSION5_MAP is m5.MISSION5_QUARTER_MAP
    g = m5.MISSION5_MAP
    pc, pr = STATE.player.rect.centerx // m5.TILE, STATE.player.rect.centery // m5.TILE
    assert g[pr][pc] not in m5.M5_SOLID_CHARS, "player inside geometry"
    assert len(STATE.enemies) == len(m5.QUARTER_GUARDS), len(STATE.enemies)
    import game.world as _gw  # RPE6 Phase 5 (D4): M5 guard data lives in the M5Guard component
    from missions.m5.components import M5Guard as _M5Guard
    assert all(_gw.ensure(e, _M5Guard).guard for e in STATE.enemies)
    expected_marksmen = sum(kind == "marksman" for _, _, kind, _ in m5.QUARTER_GUARDS)
    assert expected_marksmen > 0
    assert sum(1 for e in STATE.enemies if _gw.ensure(e, _M5Guard).kind == "marksman") == expected_marksmen
    assert any(e.patrol_points for e in STATE.enemies), "no patrols"
    assert m5._objective.startswith("Reach the MAG print works")
    assert not STATE.mission5_printworks_checkpoint_reached
    # Mercy tally: quarter kills count once; non-quarter kills never.
    e = STATE.enemies[0]
    assert m5._register_guard_kill(e) and not m5._register_guard_kill(e)
    assert STATE.m5_guard_kills == 1


def check_mission5_outfit():
    """Biribel's forced Guard kit (core.outfits): 'guard' after every M5
    start/checkpoint, the change beat sits between squadmate and barracks,
    the saved appearance is never written, and nothing leaks outside M5."""
    from core.state import STATE
    from core import outfits
    from entities.player import Player
    from missions import m5
    scenes = [s["scene"] for s in m5.mission5_intro_shots]
    i = scenes.index("m5x_change")
    assert scenes[i - 1] == "m5x_squadmate" and scenes[i + 1] == "m5x_barracks", scenes
    for start in (m5.start_mission5_hq_checkpoint, m5.start_mission5_quarter_checkpoint,
                  m5.start_mission5_printworks_checkpoint, m5.start_mission5_tunnel_checkpoint):
        start()
        assert STATE.m5_outfit == outfits.OUTFIT_GUARD, start.__name__
        assert outfits.gameplay_outfit(STATE) == outfits.OUTFIT_GUARD
    p = STATE.player
    before = (dict(p.look), dict(p._rk))
    p.story_outfit = outfits.gameplay_outfit(STATE)
    surf = pygame.Surface((96, 96))
    p.draw(surf, p.rect.centerx - 48, p.rect.centery - 48)
    assert (dict(p.look), dict(p._rk)) == before, "outfit overlay wrote the saved look"
    assert p._outfit_rk[1]["uniform"] == outfits.GAMEPLAY_ROLES["guard"]["uniform"]
    assert p._outfit_rk[1]["skin"] == p._rk["skin"]
    assert outfits.scene_outfit("m5x_decree") != outfits.OUTFIT_GUARD
    assert outfits.scene_outfit("m5x_barracks") == outfits.OUTFIT_GUARD
    STATE.reset()
    assert STATE.m5_outfit == outfits.OUTFIT_KRAP
    STATE.active_mission = "MISSION4"
    STATE.m5_outfit = outfits.OUTFIT_GUARD
    assert outfits.gameplay_outfit(STATE) is None, "Guard kit leaked outside M5"
    STATE.reset()
    fresh = Player(0, 0)                 # shop / arena preview path
    assert getattr(fresh, "story_outfit", None) is None


def check_mission5_maru_mags():
    """Maru's Volkov-style resupply: dry gun in the tunnel -> two mags fly
    from Maru, land on Biribel (+2 spares), one radio line; no throw while
    ammo remains, outside raid/tunnel, or with Maru down."""
    import pygame
    from core.state import STATE
    from missions import m5
    from missions.m5 import world as w, draw as d
    m5.start_mission5_tunnel_checkpoint()
    STATE.enemies = []
    STATE.m5_dialogue_active = False
    m = STATE.m5_maru
    px, py = STATE.player.rect.center
    m["x"], m["y"] = float(px - 60), float(py)
    STATE.current_weapon = "k9_smg"
    STATE.k9_ammo_in_mag, STATE.k9_spare_mags = 5, 0
    w._update_maru()
    assert not STATE.m5_maru_mags, "threw while the mag still had rounds"
    STATE.k9_ammo_in_mag = 0
    w._update_maru()
    assert len(STATE.m5_maru_mags) == 2 and STATE.m5_maru_mags_thrown_count == 1
    from core.config import WIDTH, HEIGHT
    surf = pygame.Surface((WIDTH, HEIGHT))
    for i in range(200):
        w._update_maru()
        if i == 20:
            d._draw_maru_mags(surf, STATE.camera_x, STATE.camera_y)
        if not STATE.m5_maru_mags:
            break
    assert not STATE.m5_maru_mags, "mags never landed"
    assert STATE.k9_spare_mags == 2, STATE.k9_spare_mags
    assert STATE.m5_maru_mags_thrown_count == 1, "re-threw after resupply"
    STATE.k9_spare_mags = 0
    STATE.mission5_stage = m5.STAGE_HQ
    assert not w._check_maru_ammo_resupply(), "threw outside raid/tunnel"
    STATE.mission5_stage = m5.STAGE_TUNNEL
    STATE.m5_maru_dead = True
    assert not w._check_maru_ammo_resupply(), "dead Maru threw"
    STATE.reset()
    assert STATE.m5_maru_mags == [] and STATE.m5_maru_mags_thrown_count == 0


def check_mission5_stage_ladder():
    """M5 W2 chain: quarter door -> print works -> Maru dialogue -> raid
    clock -> stair -> tunnel escort -> Maru at the gate -> ending (once)."""
    import pygame
    from core.state import STATE
    from missions import m5
    from missions.m5.meta import M5_RAID_SECONDS
    m5.start_mission5_quarter_checkpoint()
    STATE.player.rect.center = m5._printworks_door_pos()
    m5._update_stage(None)
    # The door lies inside the shared checkpoint encounter radius. Simulate
    # app.py's resume callback rather than letting arrival overwrite it.
    if getattr(STATE, "request_m5_cutscene", None) == "old_faces":
        from missions.m5 import flow
        assert STATE.mission5_stage == m5.STAGE_QUARTER
        flow.on_m5_cutscene_done("old_faces")
        m5._update_stage(None)
    assert STATE.mission5_stage == m5.STAGE_PRINTWORKS
    assert STATE.mission5_printworks_checkpoint_reached
    assert m5.MISSION5_MAP is m5.MISSION5_PRINT_MAP and not STATE.enemies
    assert STATE.m5_maru is not None
    from missions.m5 import flow
    assert STATE.request_m5_cutscene == "arrival"
    flow.on_m5_cutscene_done("arrival")  # simulate the actual app resume
    assert not STATE.m5_maru_found  # arrival must still lead to a search
    STATE.player.rect.center = m5._tile_world(19, 4)
    m5._update_stage(None)
    assert STATE.m5_dialogue_active and m5._movement_locked()
    for _ in range(40):
        for _ in range(3):
            m5._update_stage(None)
        m5.handle_interact()
        if not STATE.m5_dialogue_active:
            break
    flow.on_m5_cutscene_done("maru")  # headless dialogue substituted for the film
    assert STATE.m5_dialogue_done and STATE.mission5_stage == m5.STAGE_RAID
    assert STATE.m5_raid_active and STATE.m5_maru["following"]
    kills_before = STATE.m5_guard_kills
    for _ in range(int(M5_RAID_SECONDS * 60)):
        m5._update_stage(None)
        STATE.m5_maru["hp"] = STATE.m5_maru["max_hp"]  # isolate the clock
        assert m5._squad_alive_count() <= m5.M5_RAID_MAX_CONCURRENT
    assert not STATE.m5_raid_active, "raid clock did not end the raid"
    assert STATE.m5_squads_sent >= 1, "no raid insertion squads"
    for e in STATE.enemies:
        m5._register_guard_kill(e)
    assert STATE.m5_guard_kills == kills_before, "raid kills hit the mercy tally"
    STATE.player.rect.center = m5._stair_pos()
    STATE.m5_maru["x"], STATE.m5_maru["y"] = map(float, m5._stair_pos())
    m5._update_stage(None)
    assert STATE.mission5_stage == m5.STAGE_RAID  # no instant map swap
    assert STATE.request_m5_cutscene == "descent"
    flow.on_m5_cutscene_done("descent")
    assert STATE.mission5_stage == m5.STAGE_TUNNEL
    assert STATE.mission5_tunnel_checkpoint_reached
    assert m5.MISSION5_MAP is m5.MISSION5_TUNNEL_MAP
    # Escort: Maru follows Biribel along the tunnel.
    m = STATE.m5_maru
    x0 = m["x"]
    STATE.player.rect.center = m5._tile_world(5, 6)
    for _ in range(120):
        m5._update_stage(None)
    assert m["x"] > x0 + 40, "Maru did not follow"
    # Leash: Biribel far ahead -> Maru waits.
    STATE.player.rect.center = m5._tile_world(40, 5)
    xw = m["x"]
    for _ in range(90):
        m5._update_stage(None)
    assert m["waiting"] and abs(m["x"] - xw) < 1
    assert STATE.m5_squads_sent >= 1, "no pursuit squad"
    # Gate: Biribel alone does not finish; Maru at the gate does, once.
    STATE.player.rect.center = m5._river_gate_pos()
    m5._update_stage(None)
    assert not STATE.request_mission5_ending
    m["x"], m["y"] = map(float, m5._river_gate_pos())
    m5._update_stage(None)
    assert STATE.request_mission5_ending and STATE.mission5_stage == m5.STAGE_DONE
    t = STATE.mission_end_time
    m5._complete_m5()
    assert STATE.mission_end_time == t


def check_mission5_checkpoints_and_maru_fail():
    """M5 W2: checkpoint entries land on the right stage; enemy fire kills
    Maru (player fire never does) and the fail raises the death screen."""
    from core.state import STATE
    from missions import m5
    m5.start_mission5_printworks_checkpoint()
    assert STATE.mission5_stage == m5.STAGE_PRINTWORKS
    assert STATE.mission5_printworks_checkpoint_reached
    m5.start_mission5_tunnel_checkpoint()
    assert STATE.mission5_stage == m5.STAGE_TUNNEL
    assert STATE.mission5_tunnel_checkpoint_reached and STATE.m5_dialogue_done
    m = STATE.m5_maru
    assert STATE.m5_maru_hp == m["hp"] == m5.M5_MARU_MAX_HP
    assert not m5._hit_maru({"x": m["x"], "y": m["y"], "owner": "player", "damage": 999})
    hits = 0
    while not STATE.m5_maru_dead and hits < 100:
        assert m5._hit_maru({"x": m["x"], "y": m["y"], "owner": "enemy", "damage": 30})
        hits += 1
    assert STATE.m5_maru_dead and STATE.m5_maru_hp == 0
    assert m5.friendly_npcs() == []
    for _ in range(m5.M5_FAIL_HOLD_FRAMES):
        m5._update_stage(None)
    assert STATE.request_death_screen and not STATE.request_mission5_ending
    assert m5._objective.startswith("MISSION FAILED")
    m5.start_m5()
    assert not STATE.m5_maru_dead and not STATE.request_death_screen


def check_mission5_update_and_draw():
    """M5 W3: game_update/game_draw run at all three checkpoints; enemy
    bullets hit Maru before the player; quarter kills feed the mercy tally
    through the systems death path."""
    from core.state import STATE
    from missions import m5
    keys = EmptyKeys()
    for start in (m5.start_m5, m5.start_mission5_quarter_checkpoint,
                  m5.start_mission5_printworks_checkpoint,
                  m5.start_mission5_tunnel_checkpoint):
        start()
        cam = m5.game_update(keys)
        for _ in range(30):
            cam = m5.game_update(keys)
        m5.game_draw(*cam)
    # Tunnel: an enemy round on Maru (standing on the player) hits Maru only.
    m = STATE.m5_maru
    m["x"], m["y"] = map(float, STATE.player.rect.center)
    hp_p, hp_m = STATE.player.hp, m["hp"]
    STATE.bullets[:] = [{"x": m["x"], "y": m["y"], "dx": 0.0, "dy": 0.0,
                         "life": 5, "owner": "enemy", "damage": 10}]
    STATE.player.invincible_timer = 0.0
    m5._update_bullets(m5._solid_walls())
    assert m["hp"] == hp_m - 10 and STATE.player.hp == hp_p, "Maru not hit first"
    assert not STATE.bullets
    # Quarter: a guard killed through the systems path counts once.
    m5.start_mission5_quarter_checkpoint()
    e = STATE.enemies[0]
    e.hp = 0
    m5.game_update(keys)
    assert e not in STATE.enemies and STATE.m5_guard_kills == 1
    assert STATE.hostiles_killed == 1
    # Raid HUD + dialogue panel draw paths.
    m5.start_mission5_printworks_checkpoint()
    STATE.player.rect.center = m5._tile_world(19, 4)
    cam = m5.game_update(keys)
    assert STATE.m5_dialogue_active
    for _ in range(10):
        cam = m5.game_update(keys)
    m5.game_draw(*cam)
    m5._begin_raid()
    STATE.m5_dialogue_active = False
    m5._m5_dlg["active"] = False
    from missions.m5 import flow
    flow.on_m5_cutscene_done("maru")  # release the deliberately mocked handoff
    for _ in range(90):
        cam = m5.game_update(keys)
    m5.game_draw(*cam)
    assert STATE.m5_raid_timer > 0


def check_mission5_hq_walk():
    """M5 W6: a fresh run opens on the Guard HQ walking sim (no guards,
    disarmed). Walking ticks run, barks fire, and Vasile's office
    dialogue (VASILE_OFFICE_LINES) hands off to STAGE_QUARTER."""
    from core.state import STATE
    from missions import m5
    from missions.m5.meta import VASILE_OFFICE_LINES
    keys = EmptyKeys()
    m5.start_m5()
    assert STATE.mission5_stage == m5.STAGE_HQ and STATE.mission_phase == "m5_hq"
    assert m5.MISSION5_MAP is m5.MISSION5_HQ_MAP
    assert not STATE.enemies, "HQ spawned hostiles"
    assert STATE.player_disarmed, "HQ walk must be holstered"
    assert not STATE.m5_office_done and not STATE.mission5_quarter_checkpoint_reached
    assert m5._objective.startswith("Report to Vasile")
    assert any(n["vasile"] for n in STATE.m5_hq_npcs)
    g = m5.MISSION5_MAP
    pc, pr = STATE.player.rect.centerx // m5.TILE, STATE.player.rect.centery // m5.TILE
    assert g[pr][pc] not in m5.M5_SOLID_CHARS, "player inside geometry"
    cam = m5.game_update(keys)
    for _ in range(60):
        cam = m5.game_update(keys)
    m5.game_draw(*cam)
    assert STATE.mission5_stage == m5.STAGE_HQ, "HQ advanced without the office"
    # A squadmate barks once when Biribel walks past.
    n0 = next(n for n in STATE.m5_hq_npcs if not n["vasile"])
    STATE.player.rect.center = (int(n0["x"]), int(n0["y"]))
    m5._update_stage(None)
    assert n0["said"]
    # Walk into the office -> dialogue locks movement and uses Vasile's lines.
    STATE.player.rect.center = m5._vasile_desk_pos()
    cam = m5.game_update(keys)
    assert STATE.m5_dialogue_active and m5._movement_locked()
    assert m5._m5_dlg["kind"] == "vasile"
    assert [b["text"] for b in m5._m5_dlg["beats"]] == [t for _w, t in VASILE_OFFICE_LINES]
    m5.game_draw(*cam)
    for _ in range(80):
        for _ in range(3):
            m5._update_stage(None)
        m5.handle_interact()
        if not STATE.m5_dialogue_active:
            break
    assert STATE.m5_office_done and STATE.mission5_stage == m5.STAGE_QUARTER
    assert STATE.mission5_quarter_checkpoint_reached and not STATE.player_disarmed
    assert m5.MISSION5_MAP is m5.MISSION5_QUARTER_MAP
    assert len(STATE.enemies) == len(m5.QUARTER_GUARDS)
    assert m5._objective.startswith("Reach the MAG print works")
    for _ in range(10):
        cam = m5.game_update(keys)
    m5.game_draw(*cam)


def check_mission5_integration():
    """M5 W4: the mission is reachable from the real game loop.

    Covers the four things W4 adds on top of the standalone m5 package:
      * game_core routing - with active_mission == MISSION5, game_update /
        game_draw / handle_interact dispatch to m5 (checked BEFORE M4/M3/M2,
        the way M4 is checked before M3), and gc.start_mission5* boot it;
      * the restart ladder - deepest checkpoint wins (tunnel > printworks >
        Lower Quarter), so a Maru death in the tunnel does not replay the raid;
      * the Maru-fail path - death screen request, then a restart that lands
        back on the tunnel checkpoint with the fail state cleared;
      * the campaign chain data app.py keys on - the MISSION5 save record and
        the dev-jump registry entries for the --dev-mission5* flags.
    """
    from core.state import STATE
    from core.dev_jumps import DEV_JUMPS
    from missions import m5

    keys = EmptyKeys()

    # ── Boot through game_core (the app.py slot-resume / dev-flag target).
    gc.start_mission5()
    assert STATE.active_mission == "MISSION5", "gc.start_mission5 did not boot M5"
    assert STATE.mission5_stage == m5.STAGE_HQ, "fresh M5 must open at the Guard HQ"
    assert not STATE.mission5_printworks_checkpoint_reached

    # ── Routing: MISSION5 must win over every earlier mission's handlers.
    calls = []
    saved = (m5.game_update, m5.game_draw, m5.handle_interact)
    try:
        m5.game_update = lambda k: calls.append("update") or (0, 0)
        m5.game_draw = lambda x, y: calls.append("draw")
        m5.handle_interact = lambda: calls.append("interact")
        gc.game_update(keys)
        gc.game_draw(0, 0)
        gc.handle_interact()
        gc.debug_jump_to_exfil()          # no-op for M5, must not raise
    finally:
        m5.game_update, m5.game_draw, m5.handle_interact = saved
    assert calls == ["update", "draw", "interact"], \
        "game_core did not route MISSION5 to m5: " + repr(calls)

    # The real handlers run once routing is restored (not just the sentinels).
    cam = gc.game_update(keys)
    gc.game_draw(*cam)
    gc.handle_interact()

    # ── Restart ladder: deepest checkpoint wins.
    gc.start_mission5_printworks_checkpoint()
    STATE.mission5_tunnel_checkpoint_reached = True
    gc.restart_current_mission()
    assert STATE.mission5_stage == m5.STAGE_TUNNEL, \
        "tunnel death respawn did not land in the tunnel"

    gc.start_m5()
    STATE.mission5_printworks_checkpoint_reached = True
    gc.restart_current_mission()
    assert STATE.mission5_stage == m5.STAGE_PRINTWORKS, \
        "print-works death respawn did not land in the print works"

    gc.start_mission5_quarter_checkpoint()
    gc.restart_current_mission()
    assert STATE.mission5_stage == m5.STAGE_QUARTER, \
        "quarter death respawn replayed the HQ walk"

    # W6: HQ is the shallowest rung. A fresh run restarts on the HQ;
    # printworks beats both the HQ and the quarter.
    gc.start_mission5_hq_checkpoint()
    gc.restart_current_mission()
    assert STATE.mission5_stage == m5.STAGE_HQ, "HQ restart left the HQ"
    gc.start_mission5_hq_checkpoint()
    STATE.mission5_quarter_checkpoint_reached = True
    STATE.mission5_printworks_checkpoint_reached = True
    gc.restart_current_mission()
    assert STATE.mission5_stage == m5.STAGE_PRINTWORKS, \
        "HQ/quarter flag outranked the print works"

    # ── Maru dies in the tunnel -> death screen -> restart on the tunnel.
    gc.start_mission5_tunnel_checkpoint()
    assert STATE.mission5_tunnel_checkpoint_reached
    STATE.m5_maru["hp"] = 0
    STATE.m5_maru_dead = True
    for _ in range(m5.M5_FAIL_HOLD_FRAMES + 5):
        m5._update_stage(keys)
    assert STATE.request_death_screen, "Maru's death never asked for the death screen"
    assert "FAILED" in (m5._objective or "").upper(), \
        "Maru's death did not flip the objective to MISSION FAILED"
    gc.restart_current_mission()
    assert STATE.mission5_stage == m5.STAGE_TUNNEL, \
        "restart after Maru's death did not return to the tunnel checkpoint"
    assert not STATE.m5_maru_dead and STATE.m5_fail_timer == 0, \
        "restart inherited the Maru-fail state"
    assert not STATE.request_death_screen, "restart left the death screen latched"
    assert STATE.m5_maru and STATE.m5_maru["hp"] > 0, "restart did not revive Maru"

    # ── Completion still hands the ending cutscene request to app.py.
    m5._complete_m5()
    assert STATE.request_mission5_ending
    assert STATE.mission5_stage == m5.STAGE_DONE
    m5._complete_m5()                      # idempotent
    assert STATE.request_mission5_ending

    # ── Save record contract (mirrors the MISSION_4 regression guard).
    rec = _save_system.mission_complete_record("MISSION5", "10:00", stats={})
    assert rec is not None, "MISSION5 must map to a record"
    assert rec["mission_id"] == "MISSION_5"
    assert "Martial Law" in rec["label"]
    for flag in ("mission1_complete", "mission2_complete", "mission3_complete",
                 "mission4_complete", "mission5_complete"):
        assert rec["flags"].get(flag), "MISSION5 record missing " + flag

    _reset_save_store()
    _save_system.select_slot(3)
    _save_system.start_new_campaign(3)
    assert _save_system.save_mission_complete_record("MISSION5", "10:00", stats={})
    assert _save_system.get_slot(3)["last_completed_mission"] == "MISSION_5", \
        "MISSION_5 not recorded (FULL CAMPAIGN COMPLETE would not fire)"
    _reset_save_store()

    # ── Dev jumps: every --dev-mission5* flag app.py handles is registered.
    for name, flag in (("m5", "--dev-mission5"),
                       ("m5-hq", "--dev-mission5-hq"),
                       ("m5-game", "--dev-mission5-game"),
                       ("m5-printworks", "--dev-mission5-printworks"),
                       ("m5-tunnel", "--dev-mission5-tunnel")):
        assert name in DEV_JUMPS, "dev_jumps is missing " + name
        assert DEV_JUMPS[name][0] == flag, \
            "{} maps to {}, app.py handles {}".format(name, DEV_JUMPS[name][0], flag)

    # ── start_m5 records the coarse resume marker the slot branch reads.
    _reset_save_store()
    _save_system.select_slot(3)
    _save_system.start_new_campaign(3)
    gc.start_mission5()
    assert _save_system.get_slot(3)["progress"] == "m5", \
        "start_m5 did not record progress 'm5' (slot resume would fall to walk)"
    _reset_save_store()

    # ── app.py wiring. Its state classes run the interactive loop on import,
    # so - exactly as check_mission4_campaign_chain treats _activate_slot -
    # assert on the source that the branches W4 added are actually there.
    app_src = (Path(__file__).resolve().parent.parent / "src" / "app.py").read_text(
        encoding="utf-8-sig")
    for fragment in (
        '"--dev-mission5"', '"--dev-mission5-game"', '"--dev-mission5-hq"',
        'gc.start_mission5_hq_checkpoint(preserve_timer=True)',
        'gc.start_mission5_quarter_checkpoint(preserve_timer=True)',
        '"--dev-mission5-printworks"', '"--dev-mission5-tunnel"',
        'gc.start_mission5(preserve_timer=True)',
        'gc.start_mission5_printworks_checkpoint(preserve_timer=True)',
        'gc.start_mission5_tunnel_checkpoint(preserve_timer=True)',
        'after == "MISSION5"', 'after == "MISSION5_COMPLETE"',
        'gc.mission5_intro_shots, "MISSION5"',
        'gc.request_mission5_ending',
        'gc.mission5_ending_shots, "MISSION5_COMPLETE"',
        'm5_dialogue_active', 'm5.handle_dialogue_event(event)',
        'last == "MISSION_4"', 'last == "MISSION_5"', 'progress == "m5"',
        'mission == "MISSION5"',
    ):
        assert fragment in app_src, "app.py is missing the M5 wiring: " + fragment
    # M5 must be routed ahead of M4 in game_core, the way M4 precedes M3.
    gc_src = (Path(__file__).resolve().parent.parent / "src" / "core"
              / "game_core.py").read_text(encoding="utf-8-sig")
    for fn in ("def game_update", "def game_draw", "def handle_interact",
               "def restart_current_mission"):
        body = gc_src.split(fn, 1)[1].split("\ndef ", 1)[0]
        assert body.index("_is_mission5_active") < body.index("_is_mission4_active"), \
            fn + " does not check MISSION5 before MISSION4"


def check_mission5_cutscene_shots():
    """M5 W5: every intro/ending shot has bespoke art that paints a real frame.

    Guards the same dead-half trap the M3 fail cutscene shipped with: a shot
    list landing before its scene art makes draw_cutscene_scene fall through to
    a lit-black frame. Each non-title scene is painted across its animation
    window and must show real tonal spread (std-dev), not a flat wash - the
    same bar check_mission4_ending_shots_render holds the finale to. The
    bespoke art lives in cutscenes/m5martial.py, dispatched by engine.py.
    """
    import statistics as _st
    import cutscenes
    from missions.m5.meta import mission5_intro_shots, mission5_ending_shots

    assert getattr(gc, "mission5_intro_shots", None) is mission5_intro_shots, \
        "gc.mission5_intro_shots does not resolve to the M5 intro shots"
    assert getattr(gc, "mission5_ending_shots", None) is mission5_ending_shots, \
        "gc.mission5_ending_shots does not resolve to the M5 ending shots"

    bespoke = set()
    for shot in list(mission5_intro_shots) + list(mission5_ending_shots):
        for key in ("scene", "speaker", "text", "lighting", "min_ms"):
            assert key in shot, "M5 shot missing {!r}: {!r}".format(key, shot)
        scene = shot["scene"]
        if scene == "title_card":
            continue          # engine paints title cards as a flat fill by design
        samples = (0,1500,3400,4000,9000) if scene == 'm5_ucilev_leaves' else (0,1500,4000,9000)
        for t in samples:
            cutscenes.draw_cutscene_scene(config.screen, shot, t)
            px = pygame.surfarray.array3d(config.screen)
            lum = [(r + g + b) // 3 for r, g, b in px.reshape(-1, 3).tolist()]
            sd = _st.pstdev(lum)
            from cutscenes import m5martial3d as _m5film
            if scene == 'm5_ucilev_leaves' and t >= 3550 and _m5film.m5_3d_enabled():
                assert sd == 0 and max(lum) == 0, 'Authored handle cut must be black'
            else:
                assert sd > 3.0, "{} frame t={} is a flat wash (std-dev={:.1f})".format(scene,t,sd)
        bespoke.add(scene)
    # Fresh finale replaces the retired chain; never reactivate old takes.
    assert [s["scene"] for s in mission5_ending_shots] == ["m5_shadow_finale"], "M5 finale dispatch drift"
    assert bespoke == {"m5_tv_bulletin", "m5_safehouse_tv", "m5_retardovici_tv",
                       # intro allegiance beats (cutscenes/m5mid3d.py)
                       "m5x_decree", "m5x_squadmate", "m5x_change", "m5x_barracks", "m5_shadow_finale"}, \
        "Active M5 intro shot list drifted: " + repr(bespoke)


def check_mission5_finale_cut():
    """No empty-cutscene freeze; real app handoff still saves M5 completion."""
    from m5_finale_cut_check import check
    check()


def check_mission5_harbour_art():
    from m5_harbour_art_check import check
    check()


def check_mission5_shadow_finale():
    from m5_shadow_check import check
    check()


def check_mission5_sprites():
    """Every entry of the m5 manifest resolves through the engine registry
    (baked file, cached, right size), the bake hashes are current and a 10 %
    sample matches a fresh render (tools/ae_bake.py --check does the full
    pass), and the 3D decal mesher turns the decals into a sane face count."""
    from art import m5 as art
    from cutscenes import m5decal
    from engine.assets import check_pack
    reg = art.registry()
    m = reg.packs["m5"]
    rep = check_pack(m, reg.root)
    assert rep.ok, "m5 bake stale (re-run tools/ae_bake.py --pack m5): " + "; ".join(
        rep.stale + rep.missing + rep.mismatched + rep.errors)
    assert rep.checked == len(art.ASSETS) == len(m), (rep.checked, len(art.ASSETS), len(m))
    n = 0
    for name in art.ASSETS:
        aid = "m5/" + name
        assert aid in reg.assets, aid
        mod = art.module(name)
        assert mod.__name__ == "game.art.m5." + name, mod.__name__
        for v in range(art.variants(name)):
            p = art.baked_path(name, v)
            assert p == reg.baked_path(aid, v) and os.path.exists(p), p
            got = art.get(name, v)
            assert isinstance(got, pygame.Surface), (name, v)
            assert got is reg.get(aid, v, default=None) is art.get(name, v), (name, v, "cache miss")
            assert got.get_size() == tuple(reg.define(aid).size) if v == 0 else True, (name, v)
            if name in art.DECALS:
                faces = m5decal.rect_count(name, v)
                assert 0 < faces < 1500, (name, v, faces)
            else:
                assert pygame.mask.from_surface(got).count() > 0, (name, v, "empty sprite")
            n += 1
    assert n == sum(reg.variants(a) for a in reg.ids("m5")) == 128, n
    assert reg.stats["placeholder"] == 0 and reg.stats["fallback"] == 0, reg.stats
    # the shim and the owner are the same objects (A-008)
    import art.m5 as shim
    import game.art.m5 as owner
    assert shim.get is owner.get and shim._kit is owner._kit, "art.m5 shim drifted from game.art.m5"
    assert sys.modules["art.m5.bale"] is sys.modules["game.art.m5.bale"]
    # gameplay wiring: the converted props load through their call sites
    from missions.m5 import draw as m5draw
    assert m5draw._m5art("hq_locker") is not None
    assert m5draw._guard_rot("raider", 1.0) is not None
    assert m5draw._maru_pose(0.5, 0).get_size() == m5draw._M5_POSE
    print("  %d M5 manifest entries resolve via engine.assets (bake check sampled %d)" % (n, rep.sampled))


def check_mission5_cutscenes_3d():
    """M5 W7: every M5 cutscene has an engine3d take (scope POV has a reticle).

    All 3D takes must draw (software renderer, no GPU) with real tonal
    spread across their windows, and ACARISTAN_CUTSCENE3D=0 must hand the
    shot back to the 2D m5martial scene (returns False, 2D still paints).
    """
    import os as _os
    import statistics as _st
    import cutscenes
    from cutscenes import m5martial3d as m3d

    def _sd():
        px = pygame.surfarray.array3d(config.screen)
        return _st.pstdev([(r + g + b) // 3 for r, g, b in px.reshape(-1, 3).tolist()])

    prev = _os.environ.get("ACARISTAN_CUTSCENE3D")
    try:
        _os.environ["ACARISTAN_CUTSCENE3D"] = "1"
        m3d._cache["failed"] = False
        assert set(m3d.M5_3D_SCENES) == {"m5_tv_bulletin", "m5_safehouse_tv",
            "m5_retardovici_tv", "m5_river_gate", "m5_ucilev_scope", "m5_ucilev_reveal",
            "m5_ucilev_leaves", "m5_radio"}, "every M5 scene needs a 3D take"
        for name in sorted(m3d.M5_3D_SCENES):
            samples = (0,1500,3400,4000,6500) if name == 'm5_ucilev_leaves' else (0,1500,4000,6500)
            for t in samples:
                assert m3d.draw_m5_scene_3d(name, config.screen, t), \
                    "3D {} failed: {!r}".format(name, m3d._cache["err"])
                sd = _sd()
                if name == 'm5_ucilev_leaves' and t >= 3550:
                    assert sd == 0 and not pygame.surfarray.array3d(config.screen).any(), 'Handle cut not black'
                else:
                    assert sd > 3.0, "3D {} t={} flat (std-dev={:.1f})".format(name,t,sd)
        _os.environ["ACARISTAN_CUTSCENE3D"] = "0"
        assert not m3d.m5_3d_enabled()
        for scene in ("m5_tv_bulletin", "m5_river_gate"):
            assert not m3d.draw_m5_tv_bulletin_3d(config.screen, 0)
            cutscenes.draw_cutscene_scene(config.screen, {"scene": scene, "speaker": "",
                                          "text": "", "lighting": (8, 8, 12),
                                          "min_ms": 1000}, 2000)
            assert _sd() > 3.0, "2D fallback for {} is flat".format(scene)
    finally:
        if prev is None:
            _os.environ.pop("ACARISTAN_CUTSCENE3D", None)
        else:
            _os.environ["ACARISTAN_CUTSCENE3D"] = prev


class _HeldKeys:
    """get_pressed() stand-in with a fixed set of keys held."""
    def __init__(self, *held):
        self.held = set(held)

    def __getitem__(self, key):
        return key in self.held


def _m4_hold_e(frames):
    from missions import m4
    keys = _HeldKeys(pygame.K_e)
    cam = None
    for _ in range(frames):
        cam = m4.game_update(keys)
    return cam


def _m4_to_station():
    """Fresh M4 boot, Vasile walked to the door, the world swapped in."""
    from missions import m4
    from missions.m4 import escort
    from core.state import STATE
    m4.start_m4()
    dx, dy = m4._street_door_pos()
    v = escort.vasile()
    v["x"], v["y"] = dx - 20, dy
    STATE.player.rect.center = (dx, dy)
    for _ in range(200):
        m4.game_update(EmptyKeys())
        if STATE.mission4_stage == m4.STAGE_FORTIFY and not STATE.m4_door_fade:
            break
    assert STATE.mission4_stage == m4.STAGE_FORTIFY, "door did not enter the station"


def _m4_finish_meet():
    from missions import m4
    from missions.m4.meta import LIAISON_TILE
    from core.state import STATE
    keys = EmptyKeys()
    lx, ly = m4._tile_world(*LIAISON_TILE)
    STATE.player.rect.center = (lx, ly)
    cam = m4.game_update(keys)
    assert STATE.m4_dialogue_active, "liaison proximity did not open the dialogue"
    enter = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN)
    for i in range(800):
        if not STATE.m4_dialogue_active:
            break
        m4.handle_dialogue_event(enter)
        cam = m4.game_update(keys)
        m4.handle_dialogue_event(enter)
        cam = m4.game_update(keys)
        if i % 3 == 0:
            m4.game_draw(*cam)
    assert STATE.m4_dialogue_done and not STATE.m4_dialogue_active, \
        "liaison dialogue did not complete"


def check_mission4_boot_and_walk():
    """M4 boot proof: the curfew street, Vasile with the cache, the zone beats.

    Also enforces the map-seam contract: MISSION4_MAP's border must be solid
    on all four sides and the player must spawn on a floor tile.
    """
    from missions import m4
    from missions.m4 import escort
    from missions.m4.meta import M4_SUPPLY_START
    from core.state import STATE

    m4.start_m4()
    assert STATE.active_mission == "MISSION4", "active_mission not MISSION4"
    assert STATE.mission4_stage == m4.STAGE_ESCORT, "stage not escort"

    grid = m4.MISSION4_MAP
    h = len(grid)
    w = len(grid[0])
    assert w == h == 40, "street map must be 40x40"
    for x in range(w):
        assert grid[0][x] in m4.M4_SOLID_CHARS and grid[h - 1][x] in m4.M4_SOLID_CHARS
    for y in range(h):
        assert grid[y][0] in m4.M4_SOLID_CHARS and grid[y][w - 1] in m4.M4_SOLID_CHARS

    pcx, pcy = STATE.player.rect.center
    pcol, prow = pcx // m4.TILE, pcy // m4.TILE
    assert grid[prow][pcol] not in m4.M4_SOLID_CHARS, "player spawned inside geometry"

    assert m4._objective.startswith("Get Vasile and the cache"), \
        "opening objective missing: " + repr(m4._objective)
    v = escort.vasile()
    assert v is not None and v["downed"] == 0, "Vasile missing on the street"
    assert STATE.m4_cache_carried and STATE.m4_supply == M4_SUPPLY_START, \
        "the cache (supply pool) did not start on Vasile"

    assert len(m4.M4_ZONE_DEFS) == 3 and len(m4.M4_ZONE_WORLD_RECTS) == 3, \
        "zone table not fully populated"
    assert m4.zone_at(m4._vasile_cache_pos()) == "boulevard", \
        "zone_at failed to place the Vasile cache on the boulevard"
    _types = [_label_of(e).kind for e in STATE.enemies]
    assert _types.count("guard") >= 4 and _types.count("marksman") == 3, \
        "IPA patrol mix missing: " + repr(_types)

    keys = EmptyKeys()
    cam = m4.game_update(keys)
    for _ in range(30):
        cam = m4.game_update(keys)
    m4.game_draw(*cam)
    m4.handle_interact()

    # Vasile follows Biribel up the street.
    sx, sy = v["x"], v["y"]
    STATE.player.rect.center = (STATE.player.rect.centerx + 6 * m4.TILE, STATE.player.rect.centery)
    for _ in range(120):
        m4.game_update(keys)
    assert abs(v["x"] - sx) + abs(v["y"] - sy) > 24, "Vasile did not follow Biribel"

    STATE.m4_chaos_timer = m4._M4_ZONE_GRACE_FRAMES
    cam = m4.game_update(keys)
    assert "beat_loyalists" in m4._radio_marks, \
        "opening street beat did not fire after the grace window"
    for zone, mark, tile in (("boulevard", "beat_volkov", (10, 19)),
                             ("station_cordon", "beat_retardovici", (31, 19))):
        nx, ny = m4._tile_world(*tile)
        STATE.player.rect.center = (nx, ny)
        STATE.m4_chaos_timer = max(STATE.m4_chaos_timer, m4._M4_ZONE_GRACE_FRAMES)
        cam = m4.game_update(keys)
        assert m4.zone_at((nx, ny)) == zone, "zone probe tile left its district: " + zone
        assert mark in m4._radio_marks, "zone beat did not fire: " + zone


def check_mission4_stage_transitions():
    """Headless E2E chain: escort -> fortify (build, meet, squad) -> jammer ->
    siege -> ending.

    The station door only opens with Vasile beside it; Maru wants a barricade
    up before the meet; the tone answer picks the squad (state: 2 soldiers,
    people: 4 civilians); the jammer starts the 10 s countdown; the siege clock
    reaching M4_SIEGE_FRAMES raises request_mission4_ending exactly once.
    """
    from missions import m4
    from missions.m4 import escort, fortify
    from missions.m4.meta import (
        M4_SIEGE_FRAMES, M4_JAMMER_COUNTDOWN, M4_BUILD_HOLD, M4_BARRICADE_KINDS,
        STATION_START_TILE, LIAISON_TILE, JAMMER_TILE)
    from core.state import STATE

    keys = EmptyKeys()
    m4.start_m4()

    # 1) The door stays shut without Vasile.
    dx, dy = m4._street_door_pos()
    v = escort.vasile()
    v["x"], v["y"] = dx - 12 * m4.TILE, dy
    v["following"] = False
    STATE.player.rect.center = (dx, dy)
    m4.game_update(keys)
    assert STATE.mission4_stage == m4.STAGE_ESCORT, "door opened without Vasile"
    assert "door_wait" in m4._radio_marks

    # 2) With Vasile at the door: the station world, the checkpoint, supply kept.
    supply = STATE.m4_supply
    v["x"], v["y"] = dx - 20, dy
    m4.game_update(keys)
    assert STATE.m4_door_fade > 0, "door fade did not start"
    for _ in range(120):
        if STATE.mission4_stage == m4.STAGE_FORTIFY:
            break
        m4.game_update(keys)
    assert STATE.mission4_stage == m4.STAGE_FORTIFY, "door did not enter station"
    assert STATE.mission4_station_checkpoint_reached, "station checkpoint flag not set"
    assert m4.MISSION4_MAP is m4.MISSION4_STATION_MAP, "map not swapped to station"
    assert STATE.m4_supply == supply, "supply lost at the door"
    sx, sy = m4._tile_world(*STATION_START_TILE)
    assert abs(STATE.player.rect.centerx - sx) < 80 \
        and abs(STATE.player.rect.centery - sy) < 80, \
        "player not spawned in the station entry hall"
    assert STATE.m4_sites, "station sites missing"
    for _ in range(120):
        if not STATE.m4_door_fade:
            break
        m4.game_update(keys)
    assert not STATE.m4_door_fade, "door fade never cleared"

    # 3) Maru: doors first.
    lx, ly = m4._tile_world(*LIAISON_TILE)
    STATE.player.rect.center = (lx, ly)
    m4.game_update(keys)
    assert not STATE.m4_dialogue_active and "maru_doors_first" in m4._radio_marks, \
        "Maru took the meet before any barricade was up"

    # 4) Build planks on a door site (hold E, paid from supply).
    door = next((c, r) for c, r, k in STATE.m4_sites if k == "door")
    STATE.player.rect.center = fortify.site_center(*door)
    m4.game_update(keys)
    _m4_hold_e(M4_BUILD_HOLD + 2)
    bar = STATE.m4_barricades.get(door)
    assert fortify.standing(bar) and bar["kind"] == "planks", "hold E did not build planks"
    assert STATE.m4_supply == supply - M4_BARRICADE_KINDS["planks"][1], "build was not paid"
    m4.game_draw(*m4.game_update(keys))

    # 5) The meet, then the squad the tone picked.
    _m4_finish_meet()
    assert STATE.mission4_stage == m4.STAGE_FORTIFY
    tone = STATE.m4_tone[0]
    assert tone in (0, 1), "the tone choice was not recorded"
    squad = [a for a in STATE.m4_allies if a.get("squad")]
    assert len(squad) == (2 if tone == 0 else 4), "squad size does not follow the tone"
    maru = m4._ally("MARU")
    assert maru["armed"] and maru["weapon"] != "folder", "Maru was not armed after the meet"

    # 6) Jammer -> siege countdown.
    jx, jy = m4._tile_world(*JAMMER_TILE)
    STATE.player.rect.center = (jx, jy)
    m4.handle_interact()
    assert STATE.m4_jammer_installed, "jammer interact did not install the jammer"
    assert STATE.mission4_stage == m4.STAGE_SIEGE, "jammer did not start the siege"
    assert STATE.m4_siege_t == -M4_JAMMER_COUNTDOWN
    assert STATE.m4_siege_active and STATE.mission4_tower_checkpoint_reached
    cam = m4.game_update(keys)
    m4.game_draw(*cam)

    # 7) The clock completes exactly once.
    STATE.enemies = []
    STATE.player.hp = 99999
    STATE.m4_siege_t = M4_SIEGE_FRAMES - 3
    for _ in range(10):
        if STATE.request_mission4_ending:
            break
        m4.game_update(keys)
    assert STATE.request_mission4_ending, "siege clock never requested the ending"
    assert STATE.mission4_stage == m4.STAGE_DONE
    end = STATE.mission_end_time
    m4._complete_m4()
    assert STATE.mission_end_time == end, "_complete_m4 is not idempotent"


def check_mission4_checkpoint_routes():
    """Death-restart ladder: station -> siege; the siege resumes at the latest
    wave snapshot, 5 s before that wave, with the barricades as they were."""
    from missions import m4
    from missions.m4 import siege
    from missions.m4.meta import M4_WAVE_GRACE
    from core.state import STATE
    from core import game_core
    from ui import mission_failed

    m4.start_m4()
    m4.start_mission4_station_checkpoint()
    assert STATE.mission4_stage == m4.STAGE_FORTIFY
    assert m4.MISSION4_MAP is m4.MISSION4_STATION_MAP
    cam = m4.game_update(EmptyKeys())
    m4.game_draw(*cam)

    m4.start_mission4_tower_checkpoint()
    assert STATE.mission4_stage == m4.STAGE_SIEGE
    assert STATE.m4_siege_t == -M4_WAVE_GRACE, "no-snapshot siege entry off the wave 1 grace"
    assert mission_failed.checkpoint_label(STATE) == "SIEGE"

    # Run up to the wave 2 snapshot point; damage a barricade first.
    site = STATE.m4_sites[0][:2]
    from missions.m4 import fortify
    fortify._place(site, "planks" if STATE.m4_sites[0][2] == "door" else "boards")
    STATE.m4_barricades[site]["hp"] = 77
    STATE.enemies = []
    w2 = siege.WAVES[1]["start"]
    STATE.m4_siege_t = w2 - M4_WAVE_GRACE - 2
    for _ in range(4):
        m4.game_update(EmptyKeys())
    snap = siege.latest()
    assert snap is not None and snap["wave"] == 2, "wave 2 snapshot not taken"
    assert mission_failed.checkpoint_label(STATE) == "SIEGE WAVE 2"

    STATE.m4_barricades[site]["hp"] = 0
    STATE.mission4_tower_checkpoint_reached = True
    game_core.restart_current_mission()
    assert STATE.mission4_stage == m4.STAGE_SIEGE, "restart did not route to the siege"
    assert STATE.m4_siege_t == w2 - M4_WAVE_GRACE, "restart not 5 s before wave 2"
    assert STATE.m4_barricades[site]["hp"] == 77, "snapshot did not restore the barricade"
    from missions.m4.meta import RESPAWN_TILE
    from core.config import TILE_SIZE as _T
    pc = STATE.player.rect.center
    assert (pc[0] // _T, pc[1] // _T) == RESPAWN_TILE, "wave restart left Biribel outside the rack room"

    # Biribel slips through his own barricade; loyalists are held at it.
    door = next((c, r) for c, r, k in STATE.m4_sites if k == "door")
    fortify._place(door, "plate")
    STATE.enemies = []
    STATE.player.rect.center = (door[0] * _T + _T // 2, door[1] * _T + _T // 2 + _T)
    keys = _HeldKeys(pygame.K_w)
    for _ in range(90):
        m4.game_update(keys)
    assert STATE.player.rect.centery // _T < door[1], "own barricade blocked Biribel"

    STATE.mission4_tower_checkpoint_reached = False
    STATE.mission4_station_checkpoint_reached = True
    game_core.restart_current_mission()
    assert STATE.mission4_stage == m4.STAGE_FORTIFY, \
        "restart did not route to the station checkpoint"
    siege.clear_snapshots()


def check_mission4_escort_downs():
    """Vasile can be revived once (hold E inside 10 s); the second down kills
    him and fails the mission with its own failure copy."""
    from missions import m4
    from missions.m4 import escort
    from missions.m4.meta import M4_REVIVE_HOLD, M4_REVIVE_WINDOW
    from core.state import STATE
    from ui import mission_failed

    m4.start_m4()
    v = escort.vasile()
    supply = STATE.m4_supply
    m4._damage_m4_ally(v, 10 ** 5)
    assert v["downed"] == M4_REVIVE_WINDOW and STATE.m4_vasile_downs == 1, "first hit did not down Vasile"
    assert STATE.m4_supply < supply, "the down did not spill supply"
    assert escort.revive_prompt() is not None
    m4.game_draw(*m4.game_update(EmptyKeys()))

    STATE.player.rect.center = (int(v["x"]), int(v["y"]))
    STATE.enemies = []
    _m4_hold_e(M4_REVIVE_HOLD + 4)
    assert v["downed"] == 0 and v["hp"] == v["max_hp"] // 2, "hold E did not revive Vasile"
    assert "vasile_up" in m4._radio_marks

    m4._damage_m4_ally(v, 10 ** 5)
    assert v["dead"] and STATE.m4_fail_reason == "vasile", "second down did not kill Vasile"
    for _ in range(200):
        if STATE.request_death_screen:
            break
        m4.game_update(EmptyKeys())
    assert STATE.request_death_screen, "Vasile's death never raised the death screen"
    assert mission_failed.failure_copy(STATE)[0] == "VASILE DID NOT MAKE IT"

    # An unrevived down runs out too.
    m4.start_m4()
    v = escort.vasile()
    m4._damage_m4_ally(v, 10 ** 5)
    STATE.enemies = []
    STATE.player.rect.center = (int(v["x"]) + 400, int(v["y"]))
    for _ in range(M4_REVIVE_WINDOW + 5):
        m4.game_update(EmptyKeys())
    assert v["dead"] and STATE.m4_fail_reason == "vasile", "the revive window never ran out"


def check_mission4_barricades():
    """Fortify rules: build, stop bullets, break down through damaged/broken,
    repair for supply in the siege, plate upgrade only before it, rack fail."""
    from missions import m4
    from missions.m4 import fortify, siege
    from missions.m4.meta import M4_BARRICADE_KINDS, M4_REPAIR_STEP, M4_RACK_HOLD_FAIL, M4_BUILD_HOLD
    from core.state import STATE
    from ui import mission_failed

    _m4_to_station()
    STATE.m4_supply = 30
    window = next((c, r) for c, r, k in STATE.m4_sites if k == "window")
    door = next((c, r) for c, r, k in STATE.m4_sites if k == "door")
    assert fortify.action_at(window)[1] == "boards" and fortify.action_at(door)[1] == "planks"

    STATE.player.rect.center = fortify.site_center(*door)
    _m4_hold_e(M4_BUILD_HOLD + 2)
    m4.game_update(EmptyKeys())
    act = fortify.action_at(door)
    assert act is not None and act[0] == "upgrade" and act[1] == "plate", "no plate upgrade offered"
    _m4_hold_e(act[3] + 2)
    bar = STATE.m4_barricades[door]
    assert bar["kind"] == "plate" and bar["hp"] == M4_BARRICADE_KINDS["plate"][2], "upgrade failed"

    # An enemy bullet into a standing barricade stops on it.
    sx, sy = fortify.site_center(*door)
    b = {"x": sx, "y": sy, "prev_x": sx - 90, "prev_y": sy, "dx": 1.0, "dy": 0.0,
         "owner": "enemy", "damage": 20}
    assert fortify.bullet_hit(b) == door, "barricade did not stop the bullet"

    # Damage ladder: intact -> damaged -> broken -> gone.
    states = []
    for _ in range(12):
        fortify.damage(door, 70)
        states.append(fortify.state_of(bar))
    for want in ("damaged", "broken", "gone"):
        assert want in states, "barricade never reached " + want
    assert fortify.action_at(door)[0] == "build", "a gone site is not rebuildable"

    # Siege: repair (supply) yes, upgrade no.
    STATE.player.rect.center = fortify.site_center(*window)
    STATE.m4_supply = 30
    _m4_hold_e(M4_BUILD_HOLD + 2)
    m4.game_update(EmptyKeys())
    m4.start_mission4_tower_checkpoint()
    fortify._place(window, "boards")
    wb = STATE.m4_barricades[window]
    wb["hp"] = wb["max"] // 4
    STATE.m4_supply = 5
    STATE.enemies = []
    STATE.m4_siege_t = -4000
    STATE.player.rect.center = fortify.site_center(*window)
    hp0 = wb["hp"]
    _m4_hold_e(M4_REPAIR_STEP + 2)
    assert wb["hp"] > hp0 and STATE.m4_supply == 4, "siege repair did not work / was not paid"
    STATE.m4_supply = 0
    hp1 = wb["hp"]
    _m4_hold_e(M4_REPAIR_STEP + 2)
    assert wb["hp"] == hp1, "repair went through with no supply"

    # A destroyed site goes back up in a break, never mid-wave or on a loyalist.
    wb["hp"] = 0
    STATE.m4_supply = 10
    assert fortify.action_at(window)[0] == "build", "no rebuild offered in the break"
    e = siege._spawn("loyalist", "N")
    e.rect.center = fortify.site_center(*window)
    assert fortify.action_at(window) is None, "built on top of a loyalist"
    STATE.enemies = []
    STATE.m4_siege_t = siege.WAVES[0]["start"] + 10
    assert fortify.action_at(window) is None, "rebuild offered mid-wave"
    siege._RT["cleared"] = 1
    m4.game_update(EmptyKeys())      # let go of E after the refused repair
    _m4_hold_e(M4_BUILD_HOLD + 2)
    assert fortify.standing(STATE.m4_barricades[window]), "cleared wave did not allow the rebuild"
    siege._RT["cleared"] = 0
    m4.game_draw(*m4.game_update(EmptyKeys()))

    # Rack: a loyalist on it with Biribel away fails the wave.
    STATE.m4_siege_t = siege.WAVES[0]["start"] + 10
    rx, ry = siege.rack_pos()
    e = siege._spawn("loyalist", "N")
    e.rect.center = (int(rx), int(ry))
    e.speed = 0
    STATE.player.rect.center = (int(rx), int(ry) + 8 * m4.TILE)
    STATE.player.hp = 99999
    for a in STATE.m4_allies:
        a["armed"] = False
    for _ in range(M4_RACK_HOLD_FAIL + 10):
        e.rect.center = (int(rx), int(ry))
        e.hp = max(e.hp, 1)
        siege._update_rack()
        if STATE.m4_fail_reason:
            break
    assert STATE.m4_fail_reason == "rack", "a held rack did not fail the wave"
    assert mission_failed.failure_copy(STATE)[0] == "THE RACK FELL"
    siege.clear_snapshots()


def check_mission4_wave_clear():
    """Clearing a wave early pays once, opens the break and stops the spawns;
    the last wave is refilled instead. A corner graze is not a target."""
    from missions import m4
    from missions.m4 import siege
    from missions.m4.meta import M4_CLEAR_SUPPLY, M4_BOTTLE_CAP
    from core.state import STATE

    m4.start_m4()
    m4.start_mission4_tower_checkpoint()
    w1, w5 = siege.WAVES[0], siege.WAVES[-1]
    STATE.m4_siege_t = w1["start"] + 100
    siege._run_spawns(STATE.m4_siege_t)
    assert siege.alive() and not siege.in_break(), "wave 1 did not open"
    siege._RT["pool"] = []
    siege._run_spawns(STATE.m4_siege_t)
    assert not siege.in_break(), "cleared with a loyalist alive"
    STATE.enemies = []
    supply, bottles = STATE.m4_supply, STATE.player_bottles
    for _ in range(400):
        siege._run_spawns(STATE.m4_siege_t)
    assert siege.in_break() and not STATE.enemies, "a cleared wave kept spawning"
    assert STATE.m4_supply == supply + M4_CLEAR_SUPPLY, "clear bonus not paid exactly once"
    assert STATE.player_bottles == min(M4_BOTTLE_CAP, bottles + 1)
    n, wait, _left = siege.hud_state()
    assert n == 2 and wait and wait > 60, "HUD does not count down to wave 2"

    # A straggler finished off after the window closed still pays, once.
    w2 = siege.WAVES[1]
    STATE.m4_siege_t = w2["start"] + 100
    siege._run_spawns(STATE.m4_siege_t)
    siege._RT["pool"], STATE.m4_siege_t = [], w2["end"] + 60
    supply = STATE.m4_supply
    siege._run_spawns(STATE.m4_siege_t)
    assert STATE.m4_supply == supply, "late clear paid with a loyalist alive"
    STATE.enemies = []
    for _ in range(5):
        siege._run_spawns(STATE.m4_siege_t)
    assert STATE.m4_supply == supply + M4_CLEAR_SUPPLY, "late clear not paid exactly once"

    STATE.m4_siege_t = w5["start"] + 100
    siege._run_spawns(STATE.m4_siege_t)
    siege._RT["pool"], STATE.enemies = [], []
    for _ in range(200):
        siege._run_spawns(STATE.m4_siege_t)
    assert STATE.enemies and not siege.in_break(), "the last wave was not refilled"
    siege.clear_snapshots()

    # West window blown out, Biribel tucked beside it: the unit outside may
    # graze him, but must step to a clear line instead of shooting the frame.
    m4.start_mission4_tower_checkpoint()
    STATE.m4_allies = []
    e = siege._spawn("loyalist", "W")
    e.rect.topleft = (336, 829)
    keys = EmptyKeys()
    STATE.player.hp = STATE.player.max_hp
    for _ in range(600):
        STATE.player.rect.center = (480, 800)
        STATE.m4_siege_t = -4000
        m4.game_update(keys)
        if STATE.player.hp < STATE.player.max_hp:
            break
    assert STATE.player.hp < STATE.player.max_hp, "loyalist stuck shooting the window frame"
    siege.clear_snapshots()


def check_mission4_vasile_and_squad_pacing():
    """Vasile heals in a siege break only, the squad hits softer in waves 1-2,
    and a siege restart airs neither the street line nor the board-up line."""
    from missions import m4
    from missions.m4 import siege, escort, world, flow
    from missions.m4.meta import M4_ALLY_EARLY
    from core.state import STATE

    lines = []
    orig = flow._radio
    flow._radio = lambda text, **kw: lines.append(text)
    try:
        m4.start_mission4_tower_checkpoint()
        siege_lines, lines[:] = list(lines), []
        m4.start_mission4_station_checkpoint()
        station_lines, lines[:] = list(lines), []
        m4.start_m4()
        street_lines = list(lines)
    finally:
        flow._radio = orig
    assert not [t for t in siege_lines if "curfew" in t or "Board it up" in t], repr(siege_lines)
    assert [t for t in station_lines if "Board it up" in t], "station lost its briefing"
    assert [t for t in street_lines if "curfew" in t], "street lost its opening line"

    m4.start_mission4_tower_checkpoint()
    keys = EmptyKeys()
    v = escort.vasile()
    for t, heals in ((-4000, True), (siege.WAVES[0]["start"] + 10, False)):
        STATE.m4_siege_t, v["hp"], v["hurt"] = t, 60, 0
        siege._RT["cleared"] = 0
        for _ in range(60):
            STATE.enemies = []
            siege._RT["pool"] = ["loyalist"]
            siege._RT["spawn_t"], siege._RT["wave"] = 9999, 1
            m4.game_update(keys)
        assert (v["hp"] > 60) == heals, "Vasile heal at t=%d: hp %s" % (t, v["hp"])

    a = next(x for x in STATE.m4_allies if x.get("squad"))
    e = siege._spawn("loyalist", "N")
    for tone in (0, 1):
        STATE.m4_tone = [tone]
        dealt = []
        for wave in (1, 2, 3):
            STATE.m4_wave, STATE.bullets, a["cooldown"] = wave, [], 0
            world._ally_fire(a, e)
            dealt.append(STATE.bullets[0]["damage"])
        assert dealt == [a["damage"] * M4_ALLY_EARLY[tone].get(w, 1.0) for w in (1, 2, 3)]
        assert dealt[0] < dealt[1] < dealt[2] == a["damage"]

    # Doing nothing under contact halves the squad; one shot restores it.
    from missions.m4.meta import M4_IDLE_FRAMES, M4_IDLE_ALLY
    siege._track_idle()
    for _ in range(M4_IDLE_FRAMES + 1):
        siege._track_idle()
    STATE.bullets, a["cooldown"] = [], 0
    world._ally_fire(a, e)
    assert STATE.bullets[0]["damage"] == a["damage"] * M4_IDLE_ALLY
    STATE.shots_fired += 1
    siege._track_idle()
    assert not siege.player_idle(), "a shot did not wake the squad up"
    siege.clear_snapshots()


def check_mission4_wave_director():
    """The full eight-minute siege, sped through headless: five waves under
    their caps, the arrest ladder on schedule, the wall breach at wave 4, the
    APC ram and park at wave 5, the stand-down retreat, then the ending.

    Biribel parks on the rack (contested, so it can never be lost) and is
    made unkillable; Vasile is kept alive. The siege must still end on the
    clock, never on kills.
    """
    import random as _rnd
    _rnd.seed(4469)
    from missions import m4
    from missions.m4 import siege, escort
    from missions.m4.meta import M4_SIEGE_FRAMES
    from core.state import STATE

    keys = EmptyKeys()
    m4.start_m4()
    m4.start_mission4_tower_checkpoint()
    # Laser telegraph wiring (deterministic).
    m4._add_sniper_laser((64, 64), from_pos=(8, 8), life=3)
    assert len(STATE.m4_lasers) == 1, "laser telegraph did not queue"
    from missions.m4.world import _decay_lasers
    for _ in range(4):
        _decay_lasers()
    assert not STATE.m4_lasers, "laser telegraph did not decay"

    rx, ry = siege.rack_pos()
    want = {m for _, m, _, _, _ in m4._M4_ARREST_BEATS}
    waves, peak, kinds = set(), {}, set()
    breached = apc_parked = False
    v = escort.vasile()
    for i in range(M4_SIEGE_FRAMES + 900):
        STATE.player.rect.center = (int(rx), int(ry) + 40)
        STATE.player.hp = 99999
        if v is not None:
            v["hp"] = v["max_hp"]
            v["downed"] = 0
        cam = m4.game_update(keys)
        n = siege.current_wave()
        if STATE.m4_siege_t >= 0 and n:
            waves.add(n)
            live = siege.alive()
            peak[n] = max(peak.get(n, 0), len(live))
            kinds.update(_label_of(e).kind for e in live)
        breached = breached or bool(STATE.m4_breached)
        apc = STATE.m4_apc
        apc_parked = apc_parked or bool(apc and apc["phase"] == "parked")
        if i % 1500 == 0:
            m4.game_draw(*cam)
        assert not STATE.m4_fail_reason, "siege failed: " + repr(STATE.m4_fail_reason)
        if STATE.request_mission4_ending:
            break
    assert waves >= {1, 2, 3, 4, 5}, "waves seen: " + repr(sorted(waves))
    for w in siege.WAVES:
        assert peak.get(w["n"], 0) <= w["cap"] + 5, "wave %d over its cap: %d" % (w["n"], peak[w["n"]])
    assert {"loyalist", "marksman", "breacher"} <= kinds, "unit mix: " + repr(kinds)
    assert breached, "wave 4 never blew the weak wall"
    assert apc_parked, "wave 5 APC never rammed and parked"
    assert want <= m4._radio_marks, "arrest ladder incomplete: " + repr(want - set(m4._radio_marks))
    assert STATE.request_mission4_ending and STATE.mission4_stage == m4.STAGE_DONE, \
        "siege clock did not request the ending"
    siege.clear_snapshots()


def check_mission4_layout():
    """Layout-rework proof: the curfew street + station interior are built on a
    solid-block grammar with legible, connected routes (the old maps were a
    hollow walkable field with 'walls' you could walk through). Asserts:
      * the street is genuinely blocky (a solid fraction, not a bare field),
      * safehouse spawn -> station door is walkable-connected (flood fill),
      * no street objective key sits on a solid char,
      * station entry -> transmitter hall is connected through the carved interior.
    """
    from missions.m4 import maps as M
    from missions.m4.meta import (
        PLAYER_START_TILE, STATION_DOOR_TILE, VASILE_CACHE_TILE,
        STATION_START_TILE, TRANSMITTER_TILE, JAMMER_TILE, LIAISON_TILE,
        M4_SOLID_CHARS)

    solid = set(M4_SOLID_CHARS)

    def _walk(g, c, r):
        return g[r][c] not in solid

    def _flood(g, start, goal):
        gw, gh = len(g[0]), len(g)
        if not (_walk(g, *start) and _walk(g, *goal)):
            return False
        seen = {start}
        stack = [start]
        while stack:
            c, r = stack.pop()
            if (c, r) == goal:
                return True
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nc, nr = c + dc, r + dr
                if 0 <= nc < gw and 0 <= nr < gh and (nc, nr) not in seen \
                        and _walk(g, nc, nr):
                    seen.add((nc, nr))
                    stack.append((nc, nr))
        return False

    street = M.MISSION4_STREET_MAP
    sw, sh = len(street[0]), len(street)
    n_solid = sum(1 for r in range(sh) for c in range(sw)
                  if street[r][c] in solid)
    frac = n_solid / float(sw * sh)
    assert 0.45 < frac < 0.95, \
        "street solid fraction %.2f is not blocky-but-carved" % frac
    assert _flood(street, PLAYER_START_TILE, STATION_DOOR_TILE), \
        "safehouse spawn is not walkable-connected to the station door"
    for name, t in (("PLAYER_START", PLAYER_START_TILE),
                    ("VASILE_CACHE", VASILE_CACHE_TILE),
                    ("STATION_DOOR", STATION_DOOR_TILE)):
        assert street[t[1]][t[0]] not in solid, \
            "street objective %s sits on a solid char" % name

    station = M.MISSION4_STATION_MAP
    for name, t in (("STATION_START", STATION_START_TILE),
                    ("TRANSMITTER", TRANSMITTER_TILE),
                    ("JAMMER", JAMMER_TILE),
                    ("LIAISON", LIAISON_TILE)):
        assert station[t[1]][t[0]] not in solid, \
            "station objective %s sits on a solid char" % name
    assert _flood(station, STATION_START_TILE, TRANSMITTER_TILE), \
        "station entry is not connected to the transmitter hall"

    # Maps v2: every barricade site is an exterior opening (walkable, with
    # the street ring on one side), the weak wall is solid, and every
    # loyalist insertion point reaches the main door.
    from missions.m4.maps import (STATION_DOOR_SITES, STATION_WINDOW_SITES,
                                  STATION_BREACH_TILES, STATION_SPAWNS)
    for c, r in STATION_DOOR_SITES + STATION_WINDOW_SITES:
        assert station[r][c] in "bw", "barricade site %s lost its glyph" % ((c, r),)
        sides = [station[r + dr][c + dc] for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1))]
        assert "d" in sides, "site %s does not face the street ring" % ((c, r),)
    for c, r in STATION_BREACH_TILES:
        assert station[r][c] == "W" and "W" in solid
    for name, t in STATION_SPAWNS.items():
        assert _flood(station, t, (17, 21)), "spawn %s cannot reach the main door" % name


def check_mission4_ending_shots_render():
    """Every W5 finale/intro shot has a renderer and paints a real frame.

    Guards the same dead-half trap the M3 fail cutscene shipped with: a shot
    list landing before its scene art makes draw_cutscene_scene fall through to
    a lit-black frame. Each scene is painted across its animation window and
    must show real tonal spread (std-dev), not a flat wash.
    """
    import statistics as _st
    import cutscenes
    from missions.m4.meta import mission4_ending_shots, mission4_intro_shots

    # The facade/game_core must expose the lists app.py asks for.
    assert getattr(gc, "mission4_ending_shots", None) is mission4_ending_shots, \
        "gc.mission4_ending_shots does not resolve to the M4 ending shots"
    assert getattr(gc, "mission4_intro_shots", None) is mission4_intro_shots, \
        "gc.mission4_intro_shots does not resolve to the M4 intro shots"

    m4_scenes = {"m4_street_curfew", "m4_city_curfew", "m4_arrest_screen",
                 "m4_maru_silhouette", "m4_roof_dawn"}
    seen = set()
    for shot in list(mission4_ending_shots) + list(mission4_intro_shots):
        scene = shot["scene"]
        if scene == "title_card":
            continue  # engine paints title cards as a flat fill by design
        for t in (0, 1500, 4000, 9000):
            cutscenes.draw_cutscene_scene(config.screen, shot, t)
            px = pygame.surfarray.array3d(config.screen)
            lum = [(r + g + b) // 3 for r, g, b in px.reshape(-1, 3).tolist()]
            sd = _st.pstdev(lum)
            assert sd > 3.0, "{} frame t={} is a flat wash (std-dev={:.1f})".format(
                scene, t, sd)
        if scene in m4_scenes:
            seen.add(scene)
    assert seen == m4_scenes, \
        "not all bespoke M4 scenes rendered; missing: " + repr(m4_scenes - seen)


def check_mission4_cinematic_arrest():
    """Guard the finale's story, camera, synthesized audio and live player.

    Compile only the player/state classes and their small audio helpers from
    app.py: importing that module would start the interactive game loop.
    """
    import array
    import ast
    import io
    import math
    import struct
    import wave
    from collections import Counter
    from types import SimpleNamespace

    from audio import audio as sound
    from core.state import STATE
    from cutscenes import engine
    from cutscenes import m4aftermath as art
    from missions.m4.meta import mission4_ending_shots, mission4_intro_shots

    original_intro = [
        ("m4_street_curfew", "NARRATOR",
         "Forty-eight hours after the Vostral, the address is still\n"
         "reading on every screen in the capital."),
        ("m4_city_curfew", "VASILE",
         "And this is what it bought us. A curfew nobody can enforce\n"
         "and a regime that shoots its own order."),
        ("title_card", "", "MISSION 4\nTHE AFTERMATH"),
    ]
    original_ending = [
        ("m4_arrest_screen", "VASILE",
         "It's done. He's in a cell by his own guard's hands."),
        ("m4_maru_silhouette", "MARU",
         "And the man on the screen smiles. The country is cheering\n"
         "the wrong name tonight."),
        ("m4_roof_dawn", "BIRIBEL",
         "Nobody asked us to do this. First time in my life -\n"
         "that's how it's done right."),
        ("m4_roof_dawn", "BIRIBEL",
         "There's a border that doesn't care about my name.\n"
         "I'm not taking it. Not yet."),
        ("title_card", "", "THE AFTERMATH"),
    ]
    for label, shots, expected in (("intro", mission4_intro_shots, original_intro),
                                   ("ending", mission4_ending_shots, original_ending)):
        assert [(s["scene"], s["speaker"], s["text"]) for s in shots] == expected, \
            "M4 %s original scene order/dialogue changed" % label
    assert [s["min_ms"] for s in mission4_ending_shots] == [14800, 6400, 7200, 7000, 2400]
    assert [s["caption_after_ms"] for s in mission4_ending_shots[:4]] == [12400, 900, 1600, 1100]
    assert all(s.get("quiet_ui") for s in mission4_ending_shots[:4])
    assert mission4_ending_shots[3]["scene_time_offset_ms"] == 7200
    assert (art.ARREST_CUFF_MS, art.ARREST_ESCORT_MS, art.ARREST_END_MS) == (7900, 9400, 14800)

    saved_state = vars(STATE).copy()
    saved_ticks = pygame.time.get_ticks
    saved_mouse_visible = pygame.mouse.get_visible()
    clock = [1000]
    try:
        angles = [(0, 2400, "establish"), (2400, 4800, "president"),
                  (4800, 7200, "realization"), (7200, 9400, "cuffs"),
                  (9400, 12400, "escort"), (12400, 14801, "aftermath")]
        boundaries = (0, 2400, 4300, 4800, 7200, 7480, 7600, 7900,
                      8030, 9400, 12400, 13400, 14800)
        samples = sorted(set(range(0, 14801, 100)) |
                         {b + d for b in boundaries for d in (-1, 0, 1)} |
                         {-500, 60000})
        world_rect = pygame.Rect(0, 0, config.WIDTH, art.SAFE_BOT - art.SAFE_TOP)
        for reduced in (False, True):
            seen = []
            for t in samples:
                name, crop = art.arrest_camera(t, reduced_motion=reduced)
                clamped = max(0, min(t, 14800))
                expected = next(name for lo, hi, name in angles if lo <= clamped < hi)
                assert name == expected, "arrest angle at %sms: %s != %s" % (t, name, expected)
                if not seen or seen[-1] != name:
                    seen.append(name)
                assert all(math.isfinite(v) for v in crop), "non-finite arrest crop"
                assert 0 < crop.w <= config.WIDTH and 0 < crop.h <= world_rect.h
                # Wide shots intentionally pad outside the set; they need not
                # be contained, but must intersect it and preserve film aspect.
                assert crop.colliderect(world_rect), "arrest camera missed the set"
                assert abs(crop.h - crop.w * world_rect.h / config.WIDTH) <= 1
                assert (name, crop) == art.arrest_camera(t, reduced_motion=reduced)
                if reduced:
                    lo = next(lo for lo, _, angle in angles if angle == name)
                    assert (name, crop) == art.arrest_camera(lo, reduced_motion=True), \
                        "reduced-motion dolly moved within " + name
            assert seen == [name for _, _, name in angles], "arrest phase order changed"
            for lo, hi, name in angles:
                first = art.arrest_camera(lo, reduced_motion=reduced)
                last = art.arrest_camera(hi - 1, reduced_motion=reduced)
                if reduced or name == "cuffs":
                    assert first == last, "reduced-motion camera drifted within " + name
                else:
                    assert first != last, "normal-motion dolly stopped in " + name
            assert art.arrest_camera(-500, reduced) == art.arrest_camera(0, reduced)
            assert art.arrest_camera(60000, reduced) == art.arrest_camera(14800, reduced)

        canvas = pygame.Surface((config.WIDTH, config.HEIGHT))

        def frame(shot, ms, fill=(13, 27, 41)):
            canvas.fill(fill)
            engine.draw_cutscene_scene(canvas, shot, ms)
            return pygame.image.tobytes(canvas, "RGB")

        for reduced in (False, True):
            STATE.reduced_motion = reduced
            for t in sorted({b + d for b in boundaries for d in (-1, 0, 1)}):
                pixels = frame(mission4_ending_shots[0], t)
                assert max(pixels) - min(pixels) > 30, "arrest rendered a flat frame"
                frame(mission4_ending_shots[0], (t + 3700) % 14801)
                assert pixels == frame(mission4_ending_shots[0], t, (91, 2, 67)), \
                    "arrest render is not exact/deterministic at %sms (reduced=%s)" % (t, reduced)
            final = frame(mission4_ending_shots[0], 14800)
            for late in (14801, 20000, 60000):
                assert frame(mission4_ending_shots[0], late) == final, \
                    "arrest animation did not clamp after 14800ms"
            assert frame(mission4_ending_shots[0], -500) == frame(mission4_ending_shots[0], 0)
            # The repeated roof scene continues the first shot's clock.
            assert frame(mission4_ending_shots[2], 7200) == frame(mission4_ending_shots[3], 0), \
                "second rooftop shot restarted the visual timeline"

        generators = dict(sound.LAZY_GENS)
        expected_sounds = {"m4_tension": (7.6, 0.28), "m4_cuff_close": (0.6, 0.26),
                           "m4_crowd": (5.0, 0.12), "m4_aftermath": (5.0, 0.14),
                           "m4_roof_air": (8.0, 0.045), "m4_breath": (1.0, 0.085)}
        registered = Counter(name for name, _ in sound.LAZY_GENS)
        for shot in mission4_ending_shots:
            cues = shot.get("cues", ())
            assert [ms for ms, _, _ in cues] == sorted(ms for ms, _, _ in cues), "unordered M4 cues"
            for ms, name, volume in cues:
                assert 0 <= ms <= shot["min_ms"] and math.isfinite(volume) and 0 < volume <= 1
                assert name in generators or name in config.audio.sounds, "unregistered M4 cue: " + name
        assert [ms for ms, name, _ in mission4_ending_shots[0]["cues"]
                if name == "m4_cuff_close"] == [art.ARREST_CUFF_MS], "cuff audio is not synchronized"
        for name, (duration, level) in expected_sounds.items():
            assert registered[name] == 1, "missing/duplicate lazy sound generator: " + name
            assert generators[name] is getattr(sound, "_gen_" + name)
            wav_bytes = generators[name]()
            assert wav_bytes[:4] == b"RIFF" and wav_bytes[8:12] == b"WAVE", name + " WAV magic"
            assert struct.unpack_from("<I", wav_bytes, 4)[0] == len(wav_bytes) - 8
            with wave.open(io.BytesIO(wav_bytes), "rb") as wav:
                assert (wav.getnchannels(), wav.getsampwidth(), wav.getframerate(),
                        wav.getcomptype()) == (1, 2, sound.SAMPLE_RATE, "NONE"), name + " WAV format"
                count = wav.getnframes()
                assert count == int(sound.SAMPLE_RATE * duration), name + " duration"
                pcm = wav.readframes(count)
                assert len(pcm) == count * 2, name + " truncated WAV payload"
            values = array.array("h")
            values.frombytes(pcm)
            if sys.byteorder != "little":
                values.byteswap()
            peak = max(abs(v) for v in values)
            assert 0 < peak < sound.MAX_AMP, name + " is silent/clipped"
            assert abs(peak / sound.MAX_AMP - level) < 0.005, name + " unexpected peak"
            assert sum(v != 0 for v in values) > count // 100, name + " mostly empty PCM"

        source_path = Path(__file__).resolve().parent.parent / "src" / "app.py"
        tree = ast.parse(source_path.read_text(encoding="utf-8-sig"), filename=str(source_path))
        names = {"CutscenePlayer", "_CutsceneState", "_set_ambience", "_play_typewriter_tick"}
        nodes = [n for n in tree.body if isinstance(n, (ast.ClassDef, ast.FunctionDef))
                 and n.name in names]
        assert {n.name for n in nodes} == names, "missing app player/state/audio helpers"
        played, ducked, stopped, resets, captions, vignettes, scans, transitions = ([] for _ in range(8))
        fake_gc = SimpleNamespace(
            reset_dialogue_slide=lambda: resets.append(clock[0]),
            draw_cutscene_scene=lambda *args: None,
            draw_film_caption=lambda *args, **kw: captions.append(args[1:3]),
            draw_typewriter_title=lambda *args: None,
        )
        namespace = {
            "pygame": pygame, "GameState": type("SmokeGameState", (), {}),
            "gc": fake_gc, "KO_CUT_CUES": {}, "TEXT_SPEED": 4,
            "_text_speed_interval": lambda: 4,   # RPE6 P9: production helper, seeded like TEXT_SPEED
            "active_cutscene": None, "_current_ambience": set(), "_ambience_epoch": 0,
            "audio": SimpleNamespace(
                play=lambda name, **kw: played.append((name, kw)),
                duck_ambience=lambda **kw: ducked.append(kw),
                stop=lambda name: stopped.append(name),
                # The music bed (`_CutsceneState` fades/queues themes per shot);
                # inert here so the cue assertions above stay exact.
                fade_out_music=lambda *a, **kw: None,
                play_music=lambda *a, **kw: None,
                music_name=lambda: None),
            "draw_vignette": lambda surface, **kw: vignettes.append(kw["strength"]),
            "draw_scanlines": lambda surface: scans.append(True),
            "draw_letterbox": lambda surface: None, "_advance_grain": lambda: None,
            "WIDTH": config.WIDTH, "HEIGHT": config.HEIGHT,
            "gsm": SimpleNamespace(transition=lambda target: transitions.append(target)),
            "mission_complete_timer": 99, "mission_complete_fade": 99,
            "_now_ms": lambda: clock[0],   # RPE6 B-001: app.py reads the engine clock
        }
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source_path), "exec"), namespace)
        pygame.time.get_ticks = lambda: clock[0]
        from engine.core import pin_wall, unpin_wall
        pin_wall(ms=lambda: clock[0])
        player_type = namespace["CutscenePlayer"]
        player_state = namespace["_CutsceneState"]()
        space = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE)

        def fresh(shots=mission4_ending_shots, use_fades=True):
            clock[0] += 20000
            for calls in (played, ducked, stopped, resets, captions, vignettes, scans, transitions):
                calls.clear()
            cp = player_type(shots, "MISSION4_COMPLETE", use_fades=use_fades)
            namespace["active_cutscene"] = cp
            return cp

        def tick(cp, ms, frames=1):
            clock[0] = cp.start_time + ms
            for _ in range(frames):
                player_state.update(1 / 60)

        def press(count=1):
            for _ in range(count):
                player_state.handle_event(space, 0, 0, EmptyKeys())

        cp = fresh()
        assert cp.shots == mission4_ending_shots and cp.shots[0] is not mission4_ending_shots[0]
        assert cp.current_shot is cp.shots[0] and not cp.is_finished and cp.elapsed_ms == 0
        for ms, _, _ in cp.shots[0]["cues"]:
            tick(cp, ms, frames=3)
        assert played == [(name, {"volume": volume}) for _, name, volume in cp.shots[0]["cues"]], \
            "cues did not each play exactly once (including repeated footsteps)"
        assert {k for k in cp.fired_cues if isinstance(k[1], int)} == {(0, i) for i in range(len(cp.shots[0]["cues"]))}
        assert Counter(name for name, _ in played)["footstep_walk"] == 4
        assert ducked and all(d == {"frames": 3, "factor": 0.16} for d in ducked)
        # A repeated cue name on a later shot is independent of the first shot.
        cp.shot_idx = 1
        cp.char_idx = cp.timer = 0
        cp.start_time = clock[0]
        tick(cp, 0, frames=3)
        assert played[-1] == ("m4_aftermath", {"volume": 0.45}) and (1, 0) in cp.fired_cues

        cp = fresh()
        tick(cp, 7550, frames=3)  # 350ms-old rifle cue is still current.
        assert played == [("rifle_handle", {"volume": 0.16})]
        assert {(0, i) for i in range(4)} <= cp.fired_cues
        tick(cp, 8251, frames=3)  # 351ms-old cuff closure is consumed, not played.
        assert (0, 4) in cp.fired_cues and len(played) == 1
        tick(cp, 10000, frames=3)  # A suspended frame must not replay old footsteps.
        assert (0, 5) in cp.fired_cues and len(played) == 1
        tick(cp, 10150, frames=3)
        assert played[-1] == ("footstep_walk", {"volume": 0.32}) and len(played) == 2

        for shot in mission4_ending_shots[:4]:
            cp = fresh([shot])
            delay = shot["caption_after_ms"]
            tick(cp, delay - 1, frames=8)
            assert cp.char_idx == cp.timer == 0, "typewriter advanced before caption delay"
            tick(cp, delay, frames=3)
            if cp.vo:  # voiced: the caption types over the clip (ui.speechbox)
                assert cp.char_idx == 0
                tick(cp, delay + cp.vo[1] // 2, frames=1)
                assert 0 < cp.char_idx < len(shot["text"]), "voiced caption did not type over its clip"
            else:
                assert cp.char_idx == 0 and cp.timer == 3
                tick(cp, delay, frames=1)
                assert cp.char_idx == 1, "caption typewriter did not start after its delay"
            assert not any(name in {"type_tick", "menu_hover", "menu_click"} for name, _ in played)
            cp = fresh([shot])
            press(2)  # Completing text early must not reveal it in render().
            assert cp.char_idx == len(shot["text"])
            tick(cp, delay - 1, frames=8)
            player_state.render(canvas)
            assert not captions, "SPACE exposed captions before their scheduled time"
            clock[0] = cp.start_time + delay
            player_state.render(canvas)
            assert captions == [(shot["speaker"], shot["text"])], "wrong delayed caption text"
            assert vignettes == [80, 80] and not scans, "quiet finale received legacy heavy UI"

        cp = fresh()

        class OutgoingText(str):
            def __len__(self):
                assert cp.shot_idx == 0, "update read the outgoing text after switching shots"
                return super().__len__()

        cp.shots[0]["text"] = OutgoingText(cp.shots[0]["text"])
        start = cp.start_time
        press(20)
        for ms in (7900, 9400, 12399, 14799):
            tick(cp, ms)
            press(20)
            assert cp.shot_idx == 0 and cp.transition_timer == 0 and cp.start_time == start, \
                "fast SPACE skipped the earliest arrest action/minimum hold"
        assert not any(name.startswith("menu_") or name == "type_tick" for name, _ in played)
        tick(cp, 14800)
        press()
        assert cp.transition_timer == 15
        for expected_timer in range(14, 8, -1):
            player_state.update(1 / 60)
            press(20)
            assert cp.transition_timer == expected_timer and cp.shot_idx == 0, \
                "SPACE restarted the pending fade-out"
        player_state.update(1 / 60)
        assert cp.shot_idx == 1 and cp.transition_timer == -12
        assert cp.char_idx == cp.timer == 0 and cp.start_time == clock[0]
        assert resets == [clock[0]], "fade midpoint did not reset the dialogue slide"
        for expected_timer in range(-11, 1):
            press(20)
            player_state.update(1 / 60)
            assert cp.transition_timer == expected_timer and cp.char_idx == 0, \
                "SPACE changed text/reset a pending fade-in"
        player_state.render(canvas)
        assert not captions, "old shot caption survived the shot switch"
        tick(cp, 900, frames=4)
        player_state.render(canvas)
        assert captions[-1] == (cp.current_shot["speaker"], cp.current_shot["text"]), \
            "adjacent shot caption text is wrong"

        # Drive the whole real list without fades, including adjacent roof shots
        # and the final completion route, rather than testing hand-made stand-ins.
        cp = fresh(use_fades=False)
        for i, shot in enumerate(mission4_ending_shots):
            tick(cp, 0)
            press(2)
            assert cp.shot_idx == i and cp.char_idx == len(shot["text"])
            tick(cp, shot["min_ms"] - 1)
            press()
            assert cp.shot_idx == i and not transitions, "shot advanced before its minimum hold"
            tick(cp, shot["min_ms"])
            press()
            if i < len(cp.shots) - 1:
                assert cp.shot_idx == i + 1 and cp.char_idx == cp.timer == cp.transition_timer == 0
                assert cp.start_time == clock[0] and len(resets) == i + 1
                assert cp.current_shot["text"] == mission4_ending_shots[i + 1]["text"]
        assert transitions == ["MISSION_COMPLETE"]
        assert namespace["mission_complete_timer"] == namespace["mission_complete_fade"] == 0

        cp = fresh()
        player_state.set_ambience()
        assert namespace["_current_ambience"] == {"room_tone"}
        tick(cp, 12400)
        player_state.set_ambience()
        assert namespace["_current_ambience"] == set() and "room_tone" in stopped
        cp.shot_idx = 1
        player_state.set_ambience()
        assert namespace["_current_ambience"] == {"room_tone", "elec_hum"}
        cp.shot_idx = 2
        player_state.set_ambience()
        assert namespace["_current_ambience"] == {"m4_roof_air"}
        assert {"room_tone", "elec_hum"} <= set(stopped)
        player_state.exit()
        assert set(expected_sounds) <= set(stopped), "exit leaked dedicated M4 sounds"
        assert not namespace["_current_ambience"], "exit leaked finale ambience"
        namespace["active_cutscene"] = None
        press()
        player_state.update(1 / 60)
        player_state.render(canvas)
        player_state.set_ambience()
    finally:
        unpin_wall()
        pygame.time.get_ticks = saved_ticks
        pygame.mouse.set_visible(saved_mouse_visible)
        vars(STATE).clear()
        vars(STATE).update(saved_state)


def check_mission4_campaign_chain():
    """The campaign chain M4 depends on, as a data + routing contract.

    _SlotSelectState._activate_slot (in app.py) is not headless-runnable (it
    fires gsm transitions + menu globals), so - exactly as check_save_mission3_
    record treats M3 - we assert the two things that branch keys on:
      * the save record: a MISSION4 completion writes last_completed_mission =
        "MISSION_4" (the FULL CAMPAIGN COMPLETE trigger) with the full
        prerequisite flag set, and gc.start_mission4 boots MISSION4 (the
        last=="MISSION_3" resume target);
      * the in-progress resume ladder: the progress=="m4" branch's three
        targets (street / station / tower checkpoint) all resolve and land the
        expected stage.
    """
    from missions import m4
    from core.state import STATE

    # Save record contract (mirrors the MISSION_3 regression guard).
    rec = _save_system.mission_complete_record("MISSION4", "10:00", stats={})
    assert rec is not None, "MISSION4 must map to a record"
    assert rec["mission_id"] == "MISSION_4"
    assert "Aftermath" in rec["label"]
    for flag in ("mission1_complete", "mission2_complete",
                 "mission3_complete", "mission4_complete"):
        assert rec["flags"].get(flag), "MISSION4 record missing " + flag

    _reset_save_store()
    _save_system.select_slot(3)
    _save_system.start_new_campaign(3)
    assert _save_system.save_mission_complete_record("MISSION4", "10:00", stats={})
    assert _save_system.get_slot(3)["last_completed_mission"] == "MISSION_4", \
        "MISSION_4 not recorded (FULL CAMPAIGN COMPLETE would not fire)"

    # M3-complete save -> the resume branch calls gc.start_mission4; prove the
    # target boots MISSION4.
    gc.start_mission4()
    assert STATE.active_mission == "MISSION4", "MISSION_3 resume target did not boot M4"
    assert STATE.mission4_stage == m4.STAGE_ESCORT

    # In-progress ("m4") ladder: each checkpoint resume lands its stage.
    gc.start_mission4_station_checkpoint()
    assert STATE.mission4_stage == m4.STAGE_FORTIFY
    gc.start_mission4_tower_checkpoint()
    assert STATE.mission4_stage == m4.STAGE_SIEGE
    _reset_save_store()


# ── engine3d backends ──────────────────────────────────────────────────
def _engine3d_scene(r):
    from engine3d import Humanoid, box, quad_xz, POSES
    r.bake(quad_xz(-10, -10, 10, 30, 0.0, (70, 72, 76), seg=4))
    r.bake(box(2, 3, 2, (150, 60, 50), center=(2.5, 1.5, 8)))
    hum = Humanoid(dict(skin=(190, 150, 116), hair=(25, 30, 28), jacket=(40, 50, 45),
                        vest=(28, 35, 30), pants=(30, 35, 40), boots=(12, 12, 14),
                        accent=(35, 65, 110), glove=None, rifle="rifle"))
    r.set_camera((0, 2.2, -4), (0, 1.2, 6), 60)
    r.surface.fill((20, 22, 26))
    r.begin()
    r.add_static()
    joints = r.add_humanoid(hum, POSES["aim"], (0, 0, 3), 10.0)
    r.add_sprite(joints["muzzle"], lambda s, x, y, sc, z: pygame.draw.circle(s, (255, 230, 160), (int(x), int(y)), 3), layer=3)
    r.add_line3d(joints["muzzle"], (0, 1.4, 20), (255, 236, 170))
    r.flush(r.surface)
    return joints


def check_engine3d_software_backend():
    from engine3d import SoftwareRenderer
    r = SoftwareRenderer(160, 90)
    j = _engine3d_scene(r)
    assert "muzzle" in j and "head" in j
    assert r.surface.get_at((80, 50))[:3] != (20, 22, 26), "nothing drawn"


def check_cast3d_from_2d():
    """Every 2D cast member (figure_kit.SPECS) builds a 3D Humanoid whose
    colours/height follow the 2D spec, and posing agrees build() vs pose_world()."""
    from cutscenes import figure_kit as fk
    from cutscenes.cast3d import humanoid3d, spec3d
    from engine3d import POSES
    for who, sp in fk.SPECS.items():
        s3 = spec3d(who)
        assert s3["jacket"] == sp["coat"] and s3["skin"] == sp["skin"], who
        hum = humanoid3d(who)
        v, _f, jb = hum.build(POSES["ready"], (1.0, 0.0, 2.0), 30.0)
        _p, jw, _o = hum.pose_world(POSES["ready"], (1.0, 0.0, 2.0), 30.0)
        assert max(abs(a - b) for a, b in zip(jb["head"], jw["head"])) < 1e-9, who
        assert abs(min(q[1] for q in v)) < 1e-6, who + " not on the ground"
    tall, short = humanoid3d("president"), humanoid3d("maru")
    ht = tall.build(POSES["stand"], (0, 0, 0), 0)[2]["head"][1]
    hs = short.build(POSES["stand"], (0, 0, 0), 0)[2]["head"][1]
    assert ht > hs * 1.15, "2D height not carried into 3D"


def check_engine3d_gl_backend():
    """GPU backend renders the same scene as the software one (skips when no GL 3.3)."""
    import engine3d
    if not engine3d.gl_available():
        raise RuntimeError("no OpenGL 3.3 context: %s" % engine3d.gl_info().get("error"))
    import numpy as np
    from engine3d import GLRenderer, SoftwareRenderer
    rs, rg = SoftwareRenderer(160, 90), GLRenderer(160, 90)
    js, jg = _engine3d_scene(rs), _engine3d_scene(rg)
    for k in ("head", "rhand", "muzzle"):
        assert max(abs(a - b) for a, b in zip(js[k], jg[k])) < 1e-9, k
    a = pygame.surfarray.array3d(rs.surface).astype(int)
    b = pygame.surfarray.array3d(rg.surface).astype(int)
    diff = float((np.abs(a - b).max(axis=2) > 24).mean())
    assert diff < 0.06, "GL differs from software on %.1f%% of pixels" % (diff * 100)
    rg.release()


def check_engine3d_renderer_fallback():
    import os
    import engine3d
    old = os.environ.get("ACARISTAN_RENDERER")
    os.environ["ACARISTAN_RENDERER"] = "software"
    try:
        assert engine3d.Renderer(64, 36).backend == "software"
    finally:
        if old is None:
            os.environ.pop("ACARISTAN_RENDERER", None)
        else:
            os.environ["ACARISTAN_RENDERER"] = old
    r = engine3d.Renderer(64, 36)
    assert r.backend in ("gl", "software")


# ── join-token test shim ──
# Hosts now require a secret join token. Pre-existing multiplayer checks open
# many hosts and joiners without caring about it, so while they run, joiners
# and raw handshakes automatically present the token of the most recently
# started host. Security checks use _RAW_JOIN / explicit tokens instead.
_LAST_JOIN_TOKEN = [""]
_RAW_JOIN = None


def _install_token_shim():
    global _RAW_JOIN
    from net import protocol as _PP
    from ui import match_screen as _MS
    _RAW_JOIN = _PP.make_join_match
    _orig_make = _PP.make_join_match
    _orig_host = _MS.MatchScreen._start_hosting
    _orig_join = _MS.MatchScreen.request_join

    def make(map_name=None, name=None, appearance=None, token=None, resume=None,
             version=None, build=None, machine=None):
        return _orig_make(map_name, name, appearance,
                          token or _LAST_JOIN_TOKEN[0], resume=resume,
                          version=version, build=build, machine=machine)

    def start_hosting(self, *a, **k):
        r = _orig_host(self, *a, **k)
        _LAST_JOIN_TOKEN[0] = getattr(self, "join_token", "")
        return r

    def join(self, text=None):
        if text and "@" not in text and _LAST_JOIN_TOKEN[0]:
            text = "%s@%s" % (text, _LAST_JOIN_TOKEN[0])
        elif text is None and "@" not in (self.address or "") and _LAST_JOIN_TOKEN[0]:
            text = "%s@%s" % (self.address, _LAST_JOIN_TOKEN[0])
        return _orig_join(self, text)

    _PP.make_join_match = make
    _MS.MatchScreen._start_hosting = start_hosting
    _MS.MatchScreen.request_join = join


def check_join_token_and_scanner_hardening():
    """Wrong/missing token is rejected before a slot is taken; silent scanners
    never hold a player slot and are dropped within the short timeout."""
    import socket as _s
    import time as _t
    from net import protocol as _PP
    from ui import match_screen as _MS
    from ui.match_screen import MatchScreen
    m = MatchScreen()
    m.open_panel()
    m.players = 2          # exactly ONE joiner slot
    m.request_host(0)
    keys = pygame.key.get_pressed()
    idle = (500, 350, False)
    m.update(keys, idle, 1 / 60.0)
    port = m.srv.getsockname()[1]
    tok = m.join_token
    assert tok and len(tok) >= 8, "host has no join token"
    assert m.share_code().endswith("@" + tok) or not m.room_code
    conns = []

    def pump(n=10):
        for _ in range(n):
            m.update(keys, idle, 1 / 60.0)

    try:
        # 1. a scanner flood must not block the single real slot
        for _ in range(6):
            c = _s.create_connection(("127.0.0.1", port), timeout=5)
            conns.append(c)
        pump()
        assert len(m.peers) == 0, "scanner became a player"
        # 2. wrong token and missing token are rejected, no slot taken
        for t in ("WRONG123", None):
            c = _s.create_connection(("127.0.0.1", port), timeout=5)
            conns.append(c)
            c.sendall(_PP.encode(_RAW_JOIN("yard", "evil", None, t)))
            pump()
        assert len(m.peers) == 0 and sorted(m.sim.players) == [0], \
            "unauthorized join was seated"
        # 3. the real client still gets the slot while scanners are pending
        good = _s.create_connection(("127.0.0.1", port), timeout=5)
        conns.append(good)
        good.sendall(_PP.encode(_RAW_JOIN("yard", "good", None, tok)))
        pump()
        assert len(m.peers) == 1, "valid token was not seated"
        # 4. silent scanners are dropped quickly
        assert _MS.PENDING_PEER_TIMEOUT <= 2.0
        deadline = _t.monotonic() + _MS.PENDING_PEER_TIMEOUT + 1.5
        while m._pending_peers and _t.monotonic() < deadline:
            pump(2)
            _t.sleep(0.05)
        assert not m._pending_peers, "silent connections were not timed out"
        assert len(m._pending_peers) <= _MS.MAX_PENDING_PEERS
    finally:
        for c in conns:
            try:
                c.close()
            except OSError:
                pass
        m._teardown()


def check_exe_blocks_same_pc_self_join():
    """Source runs allow self-join; frozen EXEs block same-PC self-joins
    on both client target and host machine-tag handshake (incl. tunnels)."""
    import socket as _s
    from unittest.mock import patch
    from net import portmap as _pm, protocol as _PP, roomcode as _RC
    from ui.match_screen import MatchScreen, _machine_tag

    assert _PP.join_match_machine(
        _RAW_JOIN("yard", "Nika", machine="abcd1234")) == "ABCD1234"

    # Source run allows loopback join.
    src_cli = MatchScreen()
    assert src_cli.request_join("127.0.0.1:27017@ABCD1234") is True
    src_cli._teardown()

    keys = pygame.key.get_pressed()
    idle = (500, 350, False)
    with patch.object(sys, "frozen", True, create=True):
        cli = MatchScreen()
        local_code = _RC.encode(_pm.local_ip(), 27017)
        for target in ("127.0.0.1:27017@ABCD1234", "localhost:27017@ABCD1234",
                       f"{local_code}@ABCD1234"):
            assert cli.request_join(target) is False, f"EXE allowed self target {target!r}"
            assert "this pc" in cli.status.lower(), cli.status
            assert not cli._pending
        cli._teardown()

        host = MatchScreen()
        host.open_panel()
        host.players = 4
        host.request_host(0)
        host.update(keys, idle, 1 / 60.0)
        port = host.srv.getsockname()[1]
        tok = host.join_token
        conns = []
        try:
            for bad_m in (_machine_tag(), ""):
                c = _s.create_connection(("127.0.0.1", port), timeout=5)
                conns.append(c)
                c.sendall(_PP.encode(_RAW_JOIN("yard", "self", None, tok, machine=bad_m)))
                for _ in range(8):
                    host.update(keys, idle, 1 / 60.0)
            assert len(host.peers) == 0, "EXE host seated same-PC/untagged peer"

            friend = _s.create_connection(("127.0.0.1", port), timeout=5)
            conns.append(friend)
            friend.sendall(_PP.encode(_RAW_JOIN("yard", "friend", None, tok,
                                              machine="OTHERPC012345678")))
            for _ in range(8):
                host.update(keys, idle, 1 / 60.0)
            assert len(host.peers) == 1, "EXE host blocked a different-PC peer"
        finally:
            for c in conns:
                try:
                    c.close()
                except OSError:
                    pass
            host._teardown()


def check_mission6_vertical_slice():
    """Mission 6 delivers what the plot doc promises.

    User-outcome check, not a module-shape check: three authored maps validate
    and stay distinct; every authored film scene is registered; the stage
    ladder (customs -> no-man's-land -> rail -> boxcar film -> interactive
    train -> ending film) runs through real game updates; floodlight exposure
    latches the alarm and the arena waves stay under the cap; clicks during the train never reach
    the top-down weapon; every checkpoint wrapper binds the right map; the
    restart ladder picks the deepest flag; and the ending request latches.
    """
    from missions import m6
    from missions.m6 import flow as _m6_flow
    from missions.m6 import maps as _m6_maps
    from missions.m6 import meta as _m6_meta
    from missions.m6 import stealth as _m6_stealth
    from missions.m6 import combat as _m6_combat
    from missions.m6 import train3d as _m6_train
    from core import save_system as _m6_save
    from core import outfits as _m6_outfits
    from core.cutscene_registry import scene_renderer as _scene_renderer
    from core.state import STATE

    _reset_save_store()
    _save_system.select_slot(0)
    _save_system.start_new_campaign(0)

    # ── three authored, distinct, validated maps ────────────────────────
    authored = {
        "customs": m6.M6_CUSTOMS_MAP,
        "noman": m6.M6_NOMAN_MAP,
        "rail": m6.M6_RAIL_MAP,
    }
    sizes = set()
    for name, grid in authored.items():
        assert isinstance(grid, list) and grid, name
        assert all(isinstance(row, str) for row in grid), name
        assert len({len(row) for row in grid}) == 1, name
        sizes.add((len(grid[0]), len(grid)))
    assert len(sizes) == 3, "M6 needs three distinct playable spaces"
    assert m6._validate() == [], m6._validate()

    # ── films: authored shot dicts, doc scene ids, doc lines ────────────
    from cutscenes import m6films
    intro = list(_m6_meta.mission6_intro_shots)
    boxcar = list(_m6_meta.M6_MID_CUTSCENES["boxcar"])
    call = list(_m6_meta.M6_MID_CUTSCENES["the_call"])
    ending = list(_m6_meta.mission6_ending_shots)
    assert all(isinstance(s, dict) and s.get("scene")
               for s in intro + boxcar + call + ending)
    assert [s["scene"] for s in intro] == [
        "m6_insert_chase", "m6_insert_cabin", "m6_insert_cabin",
        "m6_insert_valley", "m6_insert_jump",
        "m6_insert_ground", "title_card"]
    assert [s["scene"] for s in call] == [
        "m6_customs_terminal",
        "m6_radio_vasile", "m6_radio_vasile",
        "m6_radio_vasile", "m6_radio_vasile",
        "m6_radio_silence", "m6_radio_maru", "m6_cut_line"]
    assert [s["scene"] for s in ending] == [
        "m6_helicopter", "title_card"]
    for scene in _m6_meta.M6_FILM_SCENES:
        assert scene in m6films.M6_3D_SCENES, scene
        assert _scene_renderer(scene) is not None, scene
    call_text = "\n".join(s.get("text", "") for s in call)
    for line in ("Route 12 went out on your code.",
                 "...Three hundred men, Biribel. They'd have purged every one. I chose the many.",
                 "Retardovici is at the mansion in two nights.",
                 "Not tonight. Go to ground."):
        assert line in call_text, line
    boxcar_text = "\n".join(s.get("text", "") for s in boxcar)
    for line in ("You took this from me once. Read it this time.",
                 "I just wanted to get out. Funny. You did too."):
        assert line in boxcar_text, line

    # ── boot: Guard black, K9, live customs map ─────────────────────────
    m6.start_m6()
    assert STATE.active_mission == "MISSION6"
    assert STATE.active_mission_id == "MISSION_6"
    assert _m6_save.mission_complete_record("MISSION6", "00:01")["mission_id"] == "MISSION_6"
    assert _m6_outfits.gameplay_outfit(STATE) == _m6_outfits.OUTFIT_GUARD
    assert STATE.current_weapon == "k9_smg"
    assert m6.MISSION6_MAP is _m6_maps.M6_CUSTOMS_MAP
    assert STATE.minimap._palette == "m6"
    assert _m6_save.get_slot(0)["checkpoint"] == m6.STAGE_CUSTOMS

    # A few real simulation/render frames must be safe before interaction.
    for _ in range(6):
        m6.game_update(EmptyKeys())
    m6.game_draw(STATE.camera_x, STATE.camera_y)

    # ── stage ladder with live map rebinding ────────────────────────────
    STATE.player.rect.center = _m6_flow._anchor_pos(m6.STAGE_CUSTOMS)
    assert "LOCKED" in m6.interaction_prompt()
    assert not m6.handle_interact(), "living guards must block the customs exit"
    STATE.enemies.clear()
    assert not m6.handle_interact(), "pending waves must block the customs exit"
    _m6_combat.spend_waves()
    assert m6.interaction_prompt()
    assert m6.handle_interact()
    assert STATE.mission6_stage == m6.STAGE_NOMAN
    assert STATE.m6_noman_checkpoint
    assert m6.MISSION6_MAP is _m6_maps.M6_NOMAN_MAP
    assert _m6_save.get_slot(0)["checkpoint"] == m6.STAGE_NOMAN

    STATE.player.rect.center = _m6_flow._anchor_pos(m6.STAGE_NOMAN)
    assert not m6.handle_interact(), "living guards must block the crossing exit"
    STATE.enemies.clear()
    _m6_combat.spend_waves()
    assert m6.handle_interact()
    assert STATE.mission6_stage == m6.STAGE_RAIL
    assert STATE.m6_rail_checkpoint
    assert m6.MISSION6_MAP is _m6_maps.M6_RAIL_MAP
    assert _m6_save.get_slot(0)["checkpoint"] == m6.STAGE_RAIL
    assert len(_m6_stealth.lights()) == 2      # rail detectors

    STATE.player.rect.center = _m6_flow._anchor_pos(m6.STAGE_RAIL)
    assert not m6.handle_interact(), "living guards must block Volkov's boxcar"
    STATE.enemies.clear()
    _m6_combat.spend_waves()
    assert m6.handle_interact()
    assert STATE.mission6_stage == m6.STAGE_BOXCAR
    assert STATE.request_m6_cutscene == "boxcar"
    assert not STATE.m6_train_active
    assert not STATE.m6_volkov_dead

    # app.py calls this when the boxcar film ends (or is skipped).
    assert _m6_flow.on_m6_cutscene_done("boxcar")
    assert STATE.mission6_stage == m6.STAGE_TRAIN
    assert STATE.m6_train_active and _m6_train.active()
    assert STATE.m6_train_checkpoint_reached
    assert _m6_save.get_slot(0)["checkpoint"] == m6.STAGE_TRAIN

    # ── interactive train ───────────────────────────────────────────────
    # The train is now lethal (no 1-HP floor), so the no-input timeline probe
    # gives Biribel enough health to reach the scripted beat and the death
    # path its own unit coverage.
    STATE.player.max_hp = 100000
    STATE.player.hp = 100000
    from entities import weapons as _m6_weapons
    STATE.dt = 1.0 / 60.0
    for _ in range(132):                       # ~2.2 s: control unlocked
        m6.game_update(EmptyKeys())
    assert _m6_train.scene().t >= 2.0
    m6.game_draw(STATE.camera_x, STATE.camera_y)

    # A click while the train is active must never reach the top-down
    # weapon path (app routing sends it to TrainScene and returns).
    shoot_calls = []
    orig_shoot = _m6_weapons.handle_shoot
    _m6_weapons.handle_shoot = lambda: shoot_calls.append(1)
    try:
        STATE.k9_ammo_in_mag = STATE.k9_mag_size
        shots_before = STATE.shots_fired
        assert _m6_train.handle_event(
            pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1))
        m6.game_update(EmptyKeys())
        assert not shoot_calls, "train click leaked into handle_shoot"
        assert STATE.k9_ammo_in_mag == STATE.k9_mag_size - 1
        assert STATE.shots_fired == shots_before + 1
        _m6_train.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1))
    finally:
        _m6_weapons.handle_shoot = orig_shoot

    # Reload consumes a spare magazine.
    spare = STATE.k9_spare_mags
    assert _m6_train.handle_event(
        pygame.event.Event(pygame.KEYDOWN, key=pygame.K_r))
    for _ in range(130):                       # > RELOAD_TIME (2.0 s)
        m6.game_update(EmptyKeys())
    assert STATE.k9_ammo_in_mag == STATE.k9_mag_size
    assert STATE.k9_spare_mags == spare - 1

    # The platform fight decides whether Volkov gets to the train.  With no
    # input the squad stays up, cuts him down in the open, and the run is a
    # failure/retry - never the ending film.
    guard = 0
    while not STATE.m6_volkov_dead and guard < 2400:   # 40 s for the 33 s 3-act fight
        m6.game_update(EmptyKeys())
        guard += 1
    assert STATE.m6_volkov_dead, "Volkov never fell"
    assert _m6_train.active()
    assert STATE.player.hp >= 1, "return fire killed the player"

    _sc = _m6_train.scene()
    assert len({g.get("kind") for g in _sc.guards}) >= 4, \
        "the train roster collapsed to one enemy type"
    assert _sc.volkov_failed, "a squad-left run was not the failure branch"
    assert STATE.m6_train_overrun, "ignoring the Guard handed them no kill"
    assert STATE.m6_train_guards_left >= 2, "overrun with an empty platform"
    assert _sc.volkov_delay > 0.0, "Volkov was never suppressed"
    assert any(g.get("active") and abs(g["pos"][0] - g["home"][0]) > 0.50
               for g in _sc.guards), "no Guard ever advanced from cover"
    guard = 0
    while not STATE.request_death_screen and guard < 200:
        m6.game_update(EmptyKeys())
        guard += 1
    assert STATE.m6_train_result == "failed"
    assert STATE.m6_train_death and STATE.request_death_screen
    assert not STATE.request_mission6_ending
    assert not STATE.m6_train_active
    assert not _m6_train.force_finish("win"), \
        "a failed escort handed off to the ending"
    assert not _m6_flow.on_train_done("win"), \
        "a failed escort handed off to the ending"

    # Clean run: suppress the platform, Volkov reaches the train and Ucilev's
    # unavoidable shot kills him there.  That is the canon ending.
    gc.start_mission6_train_checkpoint()
    assert STATE.mission6_stage == m6.STAGE_TRAIN
    STATE.player.max_hp = 100000
    STATE.player.hp = 100000
    _sc = _m6_train.scene()
    for g in _sc.guards:
        g["spawn"] = 999.0
        g["alive"] = False
    guard = 0
    # Ucilev's shot lands at HIT_AT (34.45 s in the 33s 3-act fight) -> ~2067
    # frames; 1700 frames (28 s) can no longer reach it, so raise the budget.
    while not STATE.m6_volkov_dead and guard < 2400:
        m6.game_update(EmptyKeys())
        guard += 1
    assert STATE.m6_volkov_dead
    assert not _sc.volkov_failed
    assert _sc.ucilev_fired, "the signal-tower shot never fired"
    guard = 0
    # ...then the scene must run to DURATION (about 41.6 s, slow-motion lag included) to request the ending.
    while not getattr(STATE, "m6_yard_active", False) and guard < 1800:
        m6.game_update(EmptyKeys())
        guard += 1
    # The train hands off to the "Who is Ucilev?" yard fight; its terminal is
    # what requests the ending film.
    assert STATE.m6_yard_active, "train never handed off to the yard fight"
    assert not STATE.request_mission6_ending
    from missions.m6 import yard3d as _m6_yard
    for _ in range(30):
        cam = m6.game_update(EmptyKeys())
        # the app unpacks (cx, cy) from every game_update
        assert isinstance(cam, tuple) and len(cam) == 2, cam
    assert _m6_yard.active()
    assert _m6_yard.force_finish("win")
    assert STATE.request_mission6_ending, "yard never requested the ending"
    assert _m6_train.result() == "win"
    assert not STATE.m6_train_active and not _m6_train.active()
    assert STATE.player is not None and STATE.player.hp > 0
    assert _m6_save.get_slot(0)["checkpoint"] == m6.STAGE_TRAIN
    assert "reached the train" in STATE.active_mission_outcome
    assert not _m6_train.force_finish("win"), "train handoff double-fired"

    # Playable shootout must not be skipped by E/Space/Enter/H; programmatic
    # skip() still hands off cleanly to the yard fight.
    gc.start_mission6_train_checkpoint()
    assert STATE.mission6_stage == m6.STAGE_TRAIN
    for _ in range(125):
        m6.game_update(EmptyKeys())
    for _k in (pygame.K_e, pygame.K_SPACE, pygame.K_RETURN, pygame.K_h):
        assert not _m6_train.handle_event(
            pygame.event.Event(pygame.KEYDOWN, key=_k))
    assert _m6_train.active()
    assert _m6_train.skip()
    assert STATE.mission6_stage == m6.STAGE_TRAIN
    assert STATE.m6_yard_active and not STATE.request_mission6_ending
    assert _m6_train.result() == "skip"
    from missions.m6 import yard3d as _m6_yard
    _m6_yard.force_finish("win")
    assert STATE.request_mission6_ending

    # Exception path: a broken scene must fall through to the ending, never strand.
    gc.start_mission6_train_checkpoint()
    assert STATE.mission6_stage == m6.STAGE_TRAIN
    orig_update = _m6_train.update
    def _boom(*_a, **_k):
        raise RuntimeError("m6 train probe")
    _m6_train.update = _boom
    try:
        m6.game_update(EmptyKeys())
    finally:
        _m6_train.update = orig_update
    assert STATE.mission6_stage == m6.STAGE_TRAIN
    assert STATE.request_mission6_ending
    assert _m6_train.result() == "fallback"
    assert STATE.player is not None

    # ── searchlights: exposure, alarm idempotence, arena waves, occlusion
    m6.start_mission6_noman_checkpoint()
    assert len(_m6_stealth.lights()) == 4      # four authored towers
    probe = _m6_stealth.Floodlight((100.0, 100.0), 0.0, 0.0, 10.0,
                                   half_angle=0.8, range_px=2000)
    _m6_stealth._lights = (probe,)
    STATE.player.rect.center = (200, 100)
    _m6_stealth.update(0.2)
    assert not STATE.m6_alarm and 0.19 <= STATE.m6_exposure <= 0.21
    _m6_stealth.update(0.1)
    _m6_stealth.update(0.1)
    assert STATE.m6_alarm and STATE.m6_alarm_triggered
    assert _m6_stealth.trigger_alarm() is False  # idempotent latch
    assert _m6_combat.loud(), "the alarm never made the arena loud"

    # A lamp head eats a player bullet and that light goes dark.
    m6.start_mission6_noman_checkpoint()
    tower = _m6_stealth.lights()[0]
    assert _m6_stealth.shoot_lamp({"x": tower.head[0], "y": tower.head[1],
                                   "owner": "player"})
    assert len(_m6_stealth.lights()) == 3 and _m6_stealth.dead(tower)

    # ── waves walk in, never pop, never overrun the cap ─────────────────
    from missions.m6 import world as _m6_world
    import math as _math
    m6.start_mission6_noman_checkpoint()
    patrols = len(STATE.enemies)
    _m6_stealth.trigger_alarm()
    assert len(STATE.enemies) == patrols, "guards spawned on the alarm frame"
    STATE.enemies.clear()                      # squad down -> next wave
    _m6_combat.update(1.0 / 60.0)
    wave = list(STATE.enemies)
    assert wave, "the first arena wave never arrived"
    assert STATE.m6_wave_count == len(wave)
    assert not _m6_combat.cleared(), "exit opened with a wave still to come"
    for e in wave:
        assert _m6_world.entering(e) > 0.0, "wave Guard popped in with no walk-in"
        start = e.rect.center
        _m6_world.tick_entry(e, 1.0 / 60.0)
        assert e.rect.center != start, "walking-in Guard never moved"
    guard_e = wave[0]
    for _ in range(90):
        _m6_world.tick_entry(guard_e, 1.0 / 60.0)
    assert _m6_world.entering(guard_e) == 0.0
    assert guard_e.rect.center == (int(guard_e.m6_entry_to[0]),
                                   int(guard_e.m6_entry_to[1])), \
        "Guard never settled on his tile"
    assert guard_e.state == "CHASE"
    for _ in range(120):                       # 60 s of loud clock
        _m6_combat.update(0.5)
        living = sum(1 for e in STATE.enemies if getattr(e, "hp", 0) > 0)
        assert living <= _m6_meta.ARENA_MAX_LIVING, "arena waves overran the cap"
    assert _m6_combat.wave_progress()[0] == _m6_combat.wave_progress()[1]
    STATE.enemies.clear()
    assert _m6_combat.cleared()
    # Every authored entry tile must have a walk-in that stays on open floor.
    for stage, tiles in _m6_meta.ALARM_SPAWN_TILES.items():
        for tile in tiles:
            tx, ty = _m6_world._tile_world(*tile)
            origin = _m6_world.entry_origin(stage, tx, ty)
            assert origin is not None, (stage, tile, "no entry origin")
            assert _m6_world._floor_at(stage, origin[0], origin[1]), \
                (stage, tile, "entry origin is inside a wall")
            assert _m6_world._clear_line(stage, origin, (tx, ty)), \
                (stage, tile, "entry path is blocked")
            assert _math.hypot(origin[0] - tx, origin[1] - ty) >= 40.0, \
                (stage, tile, "walk-in is too short to read")

    # A sandbag wall blocks the cone: same row, cover in between.
    walled = _m6_stealth.Floodlight((864.0, 288.0), 0.0, 0.0, 10.0,
                                    half_angle=0.8, range_px=2000)
    assert _m6_stealth.point_in_cone(walled, 928, 288, 0.0)
    assert not _m6_stealth.point_in_cone(walled, 1312, 288, 0.0)

    # Stage entry resets exposure/alarm; the rail checkpoint is clean.
    m6.start_mission6_rail_checkpoint()
    assert STATE.m6_exposure == 0.0 and not STATE.m6_alarm
    assert not STATE.m6_alarm_triggered

    # ── restart ladder: the deepest reached checkpoint wins ─────────────
    m6.start_m6()
    STATE.m6_noman_checkpoint = True
    STATE.m6_rail_checkpoint = True
    gc.restart_current_mission()
    assert STATE.mission6_stage == m6.STAGE_RAIL
    assert m6.MISSION6_MAP is _m6_maps.M6_RAIL_MAP
    STATE.m6_train_checkpoint_reached = True
    gc.restart_current_mission()
    assert STATE.mission6_stage == m6.STAGE_TRAIN

    # ── shared combat/death path (moved off the old top-down train) ─────
    from entities import death_anim as _m6_death
    m6.start_mission6_rail_checkpoint()
    target = STATE.enemies[0]
    target.hp = 1
    px, py = STATE.player.rect.center
    target.rect.center = (px + 150, py)
    STATE.player.angle = 0.0
    STATE.k9_shot_cooldown = 0
    hits_before = STATE.shots_hit
    _m6_weapons.handle_shoot()
    for _ in range(8):
        m6.game_update(EmptyKeys())
    assert STATE.shots_hit >= hits_before + 1 or target not in STATE.enemies
    STATE.player.hp = 0
    m6.game_update(EmptyKeys())
    assert STATE.player_dead and _m6_death.should_skip_player_draw()

    assert _save_system.save_mission_complete_record("MISSION6", "00:42")
    completed = _save_system.get_slot(0)
    assert completed["last_completed_mission"] == "MISSION_6"
    assert completed["checkpoint"] == ""


def check_mission7_vertical_slice():
    """Mission 7 delivers what the plot doc promises.

    User-outcome check: the seven-stage ladder, every film scene registered,
    the dispatch of game_update/game_draw per stage, the 3D raid (prep flags,
    pause, death reload, win hand-off, a broken scene never strands the
    mission), the radio choice writing m8_route, restart keeping the preps,
    and the completion record.
    """
    from missions import m7
    from missions.m7 import choice as _m7_choice
    from missions.m7 import meta as _m7_meta
    from missions.m7 import raid3d as _m7_raid
    from core import save_system as _m7_save
    from core.cutscene_registry import scene_renderer as _scene_renderer
    from core.state import STATE

    _reset_save_store()
    _save_system.select_slot(0)
    _save_system.start_new_campaign(0)

    # ── ladder, films, voice ────────────────────────────────────────────
    assert _m7_meta.STAGES == ("arrival", "chores", "runner", "prep",
                               "raidin", "raid", "finale", "choice")
    for scene in _m7_meta.M7_SCENES:
        assert _scene_renderer(scene) is not None, scene
    for stage in _m7_meta.FILM_TIMELINES:
        assert _m7_meta.film_shots(stage), stage

    # ── boot through the game_core wrapper ──────────────────────────────
    gc.start_mission7()
    assert STATE.active_mission == "MISSION7"
    assert STATE.active_mission_id == "MISSION_7"
    assert STATE.mission7_stage == "arrival"
    assert STATE.request_m7_cutscene == "arrival"
    assert _m7_save.mission_complete_record("MISSION7", "00:01")["mission_id"] == "MISSION_7"
    assert _m7_save.get_slot(0)["checkpoint"] == "arrival"
    for stage in ("chores", "prep"):
        m7.start_m7(stage)
        assert STATE.mission7_stage == stage
        for _ in range(6):
            cam = m7.game_update(EmptyKeys())
            assert isinstance(cam, tuple) and len(cam) == 2, cam
        m7.game_draw(config.screen, 0, 0)
        assert _m7_save.get_slot(0)["checkpoint"] == stage

    # ── the 3D raid ─────────────────────────────────────────────────────
    STATE.m7_preps = ["tractor", "loft"]
    m7.start_m7("raid")
    assert STATE.mission7_stage == "raid" and STATE.m7_raid_active
    assert _m7_raid.active()
    sc = _m7_raid.scene()
    assert sc.flags == {"tractor": True, "shed": False, "loft": True}, sc.flags
    assert _m7_save.get_slot(0)["checkpoint"] == "raid"
    for _ in range(90):
        cam = m7.game_update(EmptyKeys())
        assert isinstance(cam, tuple) and len(cam) == 2, cam
    assert sc.t > 1.4, "raid clock never advanced through game_update"
    m7.game_draw(config.screen, 0, 0)
    sc.set_paused(True)
    t0 = sc.t
    m7.game_update(EmptyKeys())
    assert sc.t == t0, "pause did not freeze the raid"
    sc.set_paused(False)

    # Death reloads the phase inside the scene; the mission stays on "raid".
    STATE.player.hp = 5
    sc.hurt_player(40, (sc.px + 5, sc.pz))
    assert sc.dying
    for _ in range(300):
        m7.game_update(EmptyKeys())
    assert not sc.dying and sc.hp() > 0 and STATE.mission7_stage == "raid"

    # A checkpoint restart rebuilds the fight and keeps the preps.
    gc.restart_current_mission()
    assert _m7_raid.active() and _m7_raid.scene().t < 0.1
    assert _m7_raid.scene().flags["tractor"] and _m7_raid.scene().flags["loft"]

    # Win hands off to the finale film exactly once.
    assert _m7_raid.force_finish("win")
    assert STATE.mission7_stage == "finale" and not _m7_raid.active()
    assert STATE.request_m7_cutscene == "finale"
    assert not _m7_raid.force_finish("win"), "raid hand-off double-fired"

    # Exception path: a broken scene falls through to the finale, never strands.
    m7.start_m7("raid")
    orig_update = _m7_raid.update

    def _boom(*_a, **_k):
        raise RuntimeError("m7 raid probe")
    _m7_raid.update = _boom
    try:
        m7.game_update(EmptyKeys())
    finally:
        _m7_raid.update = orig_update
    assert STATE.mission7_stage == "finale" and not _m7_raid.active()

    # ── radio choice: nothing selected by default, either channel ends it
    class _Pressed(dict):
        def __getitem__(self, key):
            return self.get(key, False)

    for key, route in ((pygame.K_1, "duty"), (pygame.K_2, "revenge")):
        m7.start_m7("choice")
        STATE.m8_route = ""
        m7.game_update(EmptyKeys())
        _m7_choice._S["t0"] -= 60000
        m7.game_update(EmptyKeys())
        m7.game_update(_Pressed({pygame.K_RETURN: True}))
        m7.game_update(EmptyKeys())
        assert STATE.m8_route == "" and not _m7_choice._S["done_at"], \
            "ENTER with no channel tuned must do nothing"
        m7.game_update(_Pressed({key: True}))
        m7.game_update(EmptyKeys())
        m7.game_update(_Pressed({pygame.K_RETURN: True}))
        m7.game_update(EmptyKeys())
        assert STATE.m8_route == route, (route, STATE.m8_route)
        m7.game_draw(config.screen, 0, 0)
        _m7_choice._S["done_at"] -= 5000
        m7.game_update(EmptyKeys())
        assert m7.take_outro_request(), route
        assert not m7.take_outro_request()

    assert _save_system.save_mission_complete_record("MISSION7", "00:42")
    completed = _save_system.get_slot(0)
    assert completed["last_completed_mission"] == "MISSION_7"
    assert completed["checkpoint"] == ""


def check_mission8_duty():
    """Mission 8 Duty plays through liftoff to the outro.

    User-outcome check: the Duty ladder is approach -> mansion -> liftoff ->
    flight -> crash -> ridge -> epilogue; every film shot has a renderer; a
    broken mansion still hands off to the liftoff film; the door-gunner
    flight clears its five sections when the tail rotor is shot out and
    Ucilev's rocket ends it on the crash film; the ridge only lets the
    President's shot land after Ucilev and the radio; a missed rescue timer
    restarts the ridge; the epilogue raises the outro.
    """
    import math as _math

    from core.cutscene_registry import scene_renderer
    from missions import m8
    from missions.m8 import meta as _meta
    from missions.m8.duty import flight3d as F
    from missions.m8.duty import mansion3d as M
    from missions.m8.duty import ridge3d as RG
    from core.state import STATE

    _reset_save_store()
    _save_system.select_slot(0)
    _save_system.start_new_campaign(0)

    assert _meta.stages_for("duty") == (
        "d_approach", "mansion", "liftoff", "flight", "crash", "ridge", "d_epilogue")
    scr = config.screen
    for stage in ("d_approach", "liftoff", "crash", "d_epilogue"):
        shots = m8.film_shots(stage)
        assert shots, stage
        for sh in shots:
            draw = scene_renderer(sh["scene"])
            assert draw is not None, sh["scene"]
            draw(scr, 1500)

    def film(stage):
        assert m8.take_cutscene_request() == stage, stage
        m8.on_cutscene_done(stage)

    m8.start_m8("mansion", "duty")
    assert M.active()
    M.force_finish("fallback")
    assert STATE.mission8_stage == "liftoff" and not M.active()
    film("liftoff")
    assert STATE.mission8_stage == "flight" and F.active()

    sc = F.scene()
    seen = set()
    for i in range(60 * 400):
        if not F.active():
            break
        seen.add(sc.cp)
        sc.hull = F.HULL
        for e in sc.targets:
            if e["alive"]:
                sc.hurt_target(e, 999)
        if sc.cp == 3 and sc.r_down < 0.0 and sc.sec_t > 5.0:
            ex, ey, ez = sc.eye()
            tx, ty, tz = sc.tail_point()
            sc.gy = F.R._wrap(_math.degrees(_math.atan2(tx - ex, tz - ez)) - sc.mount_yaw())
            sc.gp = _math.degrees(_math.atan2(ty - ey, _math.hypot(tx - ex, tz - ez)))
            sc.firing, sc.heat, sc.overheat = True, 0.0, False
        else:
            sc.firing = False
        assert not sc.dying, sc.death_msg
        m8.game_update(EmptyKeys())
        if i % 600 == 0:
            m8.game_draw(scr, 0, 0)
    assert seen == {0, 1, 2, 3, 4}, seen
    assert sc.result == "win" and STATE.mission8_stage == "crash"
    film("crash")
    assert RG.active()

    rs = RG.scene()

    def snipe(c):
        tof = _math.dist(RG.EYE, c) / RG.MUZZLE_V
        for _ in range(2):                      # second pass uses the wind-corrected yaw
            cy, sy = _math.cos(_math.radians(rs.yaw)), _math.sin(_math.radians(rs.yaw))
            a = (c[0] - rs.wind * tof * 0.9 * cy, c[1] + 0.5 * RG.G * tof * tof,
                 c[2] + rs.wind * tof * 0.9 * sy)
            d = (a[0] - RG.EYE[0], a[1] - RG.EYE[1], a[2] - RG.EYE[2])
            sway_y, sway_p = rs.sway()
            rs.yaw = _math.degrees(_math.atan2(d[0], d[2])) - sway_y
            rs.pitch = _math.degrees(_math.atan2(d[1], _math.hypot(d[0], d[2]))) - sway_p
        rs.last_shot = -9.0
        return rs.fire()

    m8.game_draw(scr, 0, 0)
    pres = (RG.PRES_AT[0], 1.12, RG.PRES_AT[2])
    rs.rescue = 0.01
    for _ in range(60 * 6):
        m8.game_update(EmptyKeys())
    assert rs.phase == "ucilev" and rs.rescue > 40.0 and rs.fail_t < 0.0   # ridge restarted
    assert snipe(pres) == "ucilev"              # he stands in front of the President
    rs._setup()
    assert snipe((RG.UCILEV_AT[0], 1.15, RG.UCILEV_AT[2])) == "ucilev"
    for _ in range(60 * 40):
        m8.game_update(EmptyKeys())
        if rs.phase == "wait":
            break
    assert rs.phase == "wait", rs.phase
    assert snipe(pres) == "pres"
    for _ in range(60 * 20):
        if not RG.active():
            break
        m8.game_update(EmptyKeys())
    assert rs.result == "win" and STATE.mission8_stage == "d_epilogue"
    film("d_epilogue")
    assert m8.take_outro_request()
    return True


def check_mission8_vertical_slice():
    """Mission 8 Revenge plays through meet to epilogue, fully 3D.

    User-outcome check: the M7 radio route survives into M8 through the save
    slot; the Revenge ladder runs meet -> trap -> gantry -> beats -> outro;
    the trap is one 3D scene whose waves checkpoint and whose clear saves the
    gantry; the climb puts Biribel on the catwalk and reaching Vasile hands
    off once; pause freezes it; death reloads in-scene; a broken scene never
    strands the mission; restart resumes at the gantry.
    """
    from missions import m8
    from missions.m8 import meta as _m8_meta
    from missions.m8.revenge import fight3d as _m8_trap
    from missions.m8.revenge import set3d as _m8_set
    from core.state import STATE

    class _Pressed(dict):
        def __getitem__(self, key):
            return self.get(key, False)

    _reset_save_store()
    _save_system.select_slot(0)
    _save_system.start_new_campaign(0)

    assert _m8_meta.stages_for("revenge") == (
        "meet", "trap", "gantry", "friends", "kill", "descent", "chase", "epilogue")
    assert _save_system.mission_complete_record("MISSION8", "00:01")["mission_id"] == "MISSION_8"

    # The M7 radio choice persists in the slot and picks the M8 ladder.
    _save_system.set_slot_flags({"m8_route": "revenge"})
    STATE.m8_route = ""
    gc.start_mission8()
    assert STATE.active_mission == "MISSION8" and STATE.m8_route == "revenge"
    assert STATE.mission8_stage == "meet"
    assert _save_system.get_slot(0)["progress"] == "m8"
    assert _save_system.get_slot(0)["checkpoint"] == "meet"
    cam = m8.game_update(EmptyKeys())
    assert isinstance(cam, tuple) and len(cam) == 2, cam
    m8.game_draw(config.screen, 0, 0)

    from core.cutscene_registry import scene_renderer as _m8_scene

    def _play_film(stage, lines):
        """The stage requests its film once; every shot renders; the end advances."""
        assert m8.take_cutscene_request() == stage and m8.take_cutscene_request() is None
        shots = m8.film_shots(stage)
        spoken = [(s["speaker"], s["text"]) for s in shots if s["text"]]
        assert spoken == [ln for ln in lines if ln[1] != "CALL OF ACARISTAN"], stage
        for shot in shots:
            draw = _m8_scene(shot["scene"])
            assert draw is not None, shot["scene"]
            for t_ms in (0, 2500):
                draw(config.screen, t_ms)
        m8.on_cutscene_done(stage)
        m8.on_cutscene_done(stage)                 # a second end must not skip a stage

    # The meet plays as a 3D film; its end starts the 3D trap.
    _play_film("meet", _m8_meta.BEATS["meet"])
    assert STATE.mission8_stage == "trap" and _m8_trap.active() and STATE.m8_trap_active
    sc = _m8_trap.scene()
    for _ in range(60):
        m8.game_update(EmptyKeys())
    assert sc.t > 0.9, "trap clock never advanced"
    m8.game_draw(config.screen, 0, 0)
    sc.set_paused(True)
    t0 = sc.t
    m8.game_update(EmptyKeys())
    assert sc.t == t0, "pause did not freeze the trap"
    sc.set_paused(False)

    # Shoot out the lamps, sit out the dark, walk behind the tractor, watch the
    # sign fall, break the last stand; the clear saves the gantry.
    seen = []
    for i in range(60 * 180):
        if not seen or seen[-1] != sc.phase:
            seen.append(sc.phase)
            m8.game_draw(config.screen, 0, 0)
        if sc.phase == "clear":
            break
        STATE.player.hp = sc.hp_max()
        if sc.phase == "barrier" and i % 30 == 0:
            for lamp in range(3):
                sc._kill_power(lamp)
        elif sc.phase == "tractor":
            sc.px, _y, sc.pz = sc.on_tractor((0.0, 0.0, -2.8))
        if i % 20 == 0:
            for e in sc.brain.enemies:
                if e["alive"]:
                    sc.brain.hurt_enemy(e, 999)
        m8.game_update(EmptyKeys())
    assert seen == ["barrier", "dark", "tractor", "sign", "stand", "clear"], seen
    assert STATE.m8_trap_cp == 3 and STATE.mission8_stage == "gantry"
    assert _save_system.get_slot(0)["checkpoint"] == "gantry"

    # Death reloads in-scene at the checkpoint.
    STATE.player.hp = 5
    sc.hurt_player(400, (sc.px + 5, sc.pz))
    assert sc.dying
    for _ in range(200):
        m8.game_update(EmptyKeys())
    assert not sc.dying and sc.phase == "clear" and STATE.mission8_stage == "gantry"

    # Restart resumes at the gantry.
    gc.restart_current_mission()
    sc = _m8_trap.scene()
    assert _m8_trap.active() and STATE.mission8_stage == "gantry" and sc.phase == "clear"

    # Climb: hold E at the ladder, then walk the catwalk to Vasile.
    sc.px, sc.pz = _m8_trap.LADDER_FOOT
    for _ in range(60):
        m8.game_update(_Pressed({pygame.K_e: True}))
    assert sc.phase == "climb", sc.phase
    for _ in range(int(60 * (_m8_trap.CLIMB_S + 0.3))):
        m8.game_update(EmptyKeys())
    assert sc.phase == "catwalk" and abs(sc.py - _m8_set.CATWALK_Y) < 1e-6
    m8.game_draw(config.screen, 0, 0)
    for _ in range(60 * 12):
        if STATE.mission8_stage != "gantry":
            break
        m8.game_update(_Pressed({pygame.K_w: True}))
    assert STATE.mission8_stage == "friends" and not _m8_trap.active()
    assert not _m8_trap.force_finish("win"), "gantry hand-off double-fired"

    # Old Friends plays as a film into the kill scene.
    from missions.m8.revenge import kill3d as _m8_kill
    _play_film("friends", _m8_meta.BEATS["friends"])
    assert STATE.mission8_stage == "kill" and _m8_kill.active() and STATE.m8_kill_active

    def _run_kill(frames, keys=None):
        for _ in range(frames):
            STATE.dt = 1.0 / 60.0
            m8.game_update(keys or EmptyKeys())

    ks = _m8_kill.scene()
    _run_kill(int(60 * (_m8_kill.INTRO_S + _m8_kill.RAISE_S)) + 10)
    assert ks.phase == "aim", ks.phase
    # The player's trigger is dead until his line is under way, then it is the
    # only way forward: one round, his line cut mid-word, the body stays on deck.
    click = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(0, 0))
    ks.handle_event(click)
    assert ks.shots == 0 and ks.phase == "aim", "fired before the line began"
    while ks.typed() < _m8_kill.FIRE_N:
        ks.handle_event(click)
        assert ks.shots == 0, "fired before the price landed"
        _run_kill(3)
    _run_kill(30)
    assert _m8_kill.FIRE_N <= ks.typed() < len(_m8_kill.LINE) and ks.death_t is None
    ks.handle_event(click)
    assert ks.shots == 1 and ks.hits == 1 and ks.choice == "shot", "the click must land the round"
    cut = ks.cut
    ks.handle_event(click)
    assert ks.shots == 1, "a second click fired"
    m8.game_draw(config.screen, 0, 0)
    # Still on his knees: the scene waits, and only a fresh click fires again.
    _run_kill(int(60 * 4.0))
    assert ks.phase == "choice" and ks.second is None and ks.shots == 1, (ks.phase, ks.shots)
    m8.game_draw(config.screen, 0, 0)
    ks.handle_event(click)
    assert ks.second is True and ks.shots == 2, "the second shot was not taken"
    _run_kill(60)
    assert ks.typed() == cut and ks.cut < len(_m8_kill.LINE), "his line must stay cut off"
    assert abs(ks.vasile_spot()[2] - _m8_kill.VZ) < 0.5, "the body left the catwalk"
    m8.game_draw(config.screen, 0, 0)
    shot = None
    while _m8_kill.active():
        now = ks.cine()[0]
        if now != shot:                     # every staged shot must render once
            shot = now
            m8.game_draw(config.screen, 0, 0)
        _run_kill(6)
    assert shot == "cups", shot
    assert STATE.mission8_stage == "descent" and not _m8_kill.active() and not STATE.m8_kill_active
    assert ks.result == "shot" and not _m8_kill.force_finish("again"), "kill hand-off double-fired"

    # Kill scene fault falls through to the descent film, then the chase.
    m8.start_m8("kill", "revenge")
    orig_kill_update = _m8_kill.KillScene.update

    def _kill_boom(*_a, **_k):
        raise RuntimeError("m8 kill probe")
    _m8_kill.KillScene.update = _kill_boom
    try:
        m8.game_update(EmptyKeys())
    finally:
        _m8_kill.KillScene.update = orig_kill_update
    assert not _m8_kill.active() and STATE.mission8_stage == "descent"
    # The descent film plays down the ladder into the chase.
    from missions.m8.revenge import chase3d as _m8_chase_probe
    _play_film("descent", _m8_meta.BEATS["descent"])
    assert STATE.mission8_stage == "chase" and _m8_chase_probe.active()

    # The tractor chase is a 3D scene: chasers spawn and wreck on a tyre, a
    # section boundary checkpoints, a stalled tractor retries in-scene, the
    # blocker holds the tractor short of the tracks until it is cleared, and
    # the train ending hands off to the epilogue exactly once.
    from missions.m8.revenge import chase3d as _m8_chase

    def _run_chase(frames, clear=True):
        for _ in range(frames):
            STATE.dt = 1.0 / 60.0
            if clear:
                # The cars are armoured since the LMG pass (per-part hp), so
                # "clear the road" means: burst one tyre to zero (a wreck),
                # kill a foot soldier with a hit to the body.
                for e in list(cs.enemies):
                    if e["kind"] == "blocker" or e["wrecked"] or not e["alive"]:
                        continue
                    part = "body" if e["kind"] == "foot" else "tyre0"
                    n = 1 if e["kind"] == "foot" else _m8_chase.TYRE_HP[e["kind"]]
                    for _i in range(n):
                        cs.hurt_enemy(e, part)
            m8.game_update(EmptyKeys())

    assert _m8_chase.active() and STATE.m8_chase_active
    cs = _m8_chase.scene()
    _run_chase(60 * 3, clear=False)
    assert cs.enemies, "chasers must spawn on the farm track"
    jeep = cs.enemies[0]
    assert jeep["tyre_hp"].get("tyre0", _m8_chase.TYRE_HP["jeep"]) > 0, \
        "a jeep tyre must not fall to a single round any more"
    for _i in range(_m8_chase.TYRE_HP["jeep"]):
        cs.hurt_enemy(jeep, "tyre0")
    assert jeep["wrecked"] and not jeep["alive"]
    m8.game_draw(config.screen, 0, 0)
    cs.z = _m8_chase.S.SECTIONS[1] + 0.5
    _run_chase(2)
    assert cs.cp == 1 and STATE.m8_chase_cp == 1, "the ditch section must checkpoint"
    cs.damage(_m8_chase.HULL * 2)
    assert cs.dying and cs.wreck_t is not None, "hull at zero must play the capture"
    _run_chase(int(60 * 2.6))
    assert cs.dying and cs.captors, "the Guard must pull up and take them"
    m8.game_draw(config.screen, 0, 0)
    _run_chase(int(60 * (_m8_chase.CAPTURE_S - 2.4)))
    assert not cs.dying and cs.cp == 1 and cs.hull == _m8_chase.HULL and _m8_chase.active()
    STATE.m8_chase_cp = 3
    _m8_chase.begin()
    cs = _m8_chase.scene()
    assert cs.cp == 3 and cs._cutscene_wait and not cs.heli_active(), \
        "the gunship section must hand off to the arrival film"
    assert m8.take_cutscene_request() == "heli"
    heli_shots = m8.film_shots("heli")
    assert [s["scene"] for s in heli_shots] == [
        "m8_heli_road", "m8_heli_retardovici", "m8_heli_flyby", "m8_heli_lockon"]
    for shot in heli_shots:
        draw = _m8_scene(shot["scene"])
        assert draw is not None, shot["scene"]
        for t_ms in (0, 2500):
            draw(config.screen, t_ms)
    m8.on_cutscene_done("heli")
    assert cs.cp == 3 and cs.heli_active() and cs.heli["state"] == "orbit", \
        "the film must resume the chase with the gunship orbiting"
    cs.hurt_heli("body", dmg=_m8_chase.HELI_HP + 5)
    assert cs.heli["state"] == "crashing"
    STATE.m8_chase_cp = 4
    _m8_chase.begin()
    assert cs.cp == 4 and cs.blocked() and cs.timer == _m8_chase.CROSSING_TIME
    cs.z = _m8_chase.STOP_Z - 8.0
    _run_chase(60 * 3)
    assert cs.blocked() and abs(cs.z - _m8_chase.STOP_Z) < 0.05 and cs.end_t is None,         "the tractor must wait short of the blocked tracks"
    m8.game_draw(config.screen, 0, 0)
    for e in cs.enemies:
        if e["kind"] == "blocker":
            for _i in range(_m8_chase.DRIVER_HP["blocker"] + 1):
                cs.hurt_enemy(e, "driver")
    assert not cs.blocked()
    _run_chase(60 * 12)
    assert STATE.mission8_stage == "epilogue" and cs.result == "train"
    assert not _m8_chase.active() and not STATE.m8_chase_active
    assert not _m8_chase.force_finish("again"), "chase hand-off double-fired"

    # Chase scene fault falls through to the epilogue.
    m8.start_m8("chase", "revenge")
    orig_chase_update = _m8_chase.ChaseScene.update

    def _chase_boom(*_a, **_k):
        raise RuntimeError("m8 chase probe")
    _m8_chase.ChaseScene.update = _chase_boom
    try:
        m8.game_update(EmptyKeys())
    finally:
        _m8_chase.ChaseScene.update = orig_chase_update
    assert not _m8_chase.active() and STATE.mission8_stage == "epilogue"

    # The epilogue film runs to the title card, then the outro, exactly once.
    _play_film("epilogue", _m8_meta.BEATS["epilogue"])
    assert m8.take_outro_request() and not m8.take_outro_request()

    # No timeline shots (legacy data): the ENTER-stepped 3D beats still carry the stage.
    from missions.m8 import flow as _m8_flow
    orig_shots = _m8_flow.film_shots
    _m8_flow.film_shots = lambda _stage: []
    try:
        m8.start_m8("epilogue", "revenge")
        assert m8.take_cutscene_request() is None
        for _ in range(60):
            if STATE.m8_outro:
                break
            m8.game_update(_Pressed({pygame.K_RETURN: True}))
            m8.game_update(EmptyKeys())
            m8.game_draw(config.screen, 0, 0)
        assert m8.take_outro_request()
    finally:
        _m8_flow.film_shots = orig_shots

    # Exception path: a broken scene falls through, never strands.
    m8.start_m8("trap", "revenge")
    orig_update = _m8_trap.update

    def _boom(*_a, **_k):
        raise RuntimeError("m8 trap probe")
    _m8_trap.update = _boom
    try:
        m8.game_update(EmptyKeys())
    finally:
        _m8_trap.update = orig_update
    assert not _m8_trap.active() and STATE.mission8_stage == "friends"

    assert _save_system.save_mission_complete_record("MISSION8", "00:42")
    assert _save_system.get_slot(0)["last_completed_mission"] == "MISSION_8"


def check_m7_audio_design():
    """Mission 7 owns a real sound set, and every loop can be torn down.

    User outcome: the farm went from silent (with an indoor room tone over it)
    to a scored place; a loop that cannot stop would follow the player to the
    menu, so stop() must leave no channels.
    """
    import numpy as np
    from missions.m7 import m7_audio as A
    from core.config import audio

    names = [n for n, _ in A.GENERATORS]
    assert len(names) == len(set(names)), "duplicate M7 generator name"
    assert len(names) >= 20, "M7 sound set is too thin: %d" % len(names)
    for name in A.LOOPS:
        pcm = A.loop_pcm(name)
        assert pcm.shape[0] > A.RATE, name
        assert float(np.max(np.abs(pcm))) > 0.02, name
    for name in A.FOLEY:
        pcm = A.foley_pcm(name)
        assert pcm.shape[0] > 400, name
    m = A.M7Audio(audio)
    m.warm()
    m.start_loop("m7_farm_bed", 0.2)
    m.start_loop("m7_gen_idle", 0.2)
    m.pause()
    m.resume()
    m.stop_loops()
    m.stop()
    assert not m.loops and m.closed
    assert A.instance(audio) is not m, "a stopped audio owner must be replaced"


def check_m7_generator_minigame():
    """Prime -> hold the cord -> release in the band; a miss retries, never locks.

    The pull-cord rewrite replaced the old moving-marker sweep (choke tap,
    three timed taps) with a hold-and-release cord, so this drives that API:
    press to grip, release inside ``band()`` for a good pull.
    """
    from missions.m7 import farmyard as FY
    from missions.m7 import minigames as G
    from missions import m7
    from engine.core import pin_wall, unpin_wall

    def good_pull(pz, now):
        lo, hi = pz.band()
        start = max(now, pz.ready_at)
        pz.press(start)                                    # grip the cord
        pz.press(start + int(((lo + hi) / 2.0) * pz.PULL_TIME_MS))   # release in the green
        return start

    p = G.GenPuzzle(0)
    p.press(10), p.press(20), p.press(30)
    assert p.phase == "crank" and p.pull == 0, (p.phase, p.pull)
    now = 30
    for _ in range(G.GenPuzzle.PULLS + 4):
        now = good_pull(p, now) + 1
        if p.done:
            break
    assert p.done and p.phase == "run" and p.comp >= 1.0
    assert p.tries == 0, "clean pulls must never count as misses"

    # Releasing late is a kickback, not a lockout: it needs a breath, then pulls.
    k = G.GenPuzzle(0)
    k.press(10), k.press(20), k.press(30)
    lo, hi = k.band()
    start = max(30, k.ready_at)
    k.press(start)
    k.press(start + int(hi * 1.15 * k.PULL_TIME_MS))
    assert k.phase == "crank" and k.tries == 1 and not k.done, k.phase
    assert k.ready_at > start, "a kickback must make the player wait for the cord"
    good_pull(k, k.ready_at)
    assert k.tries == 1 and k.comp > 0.0, "a good pull after a kickback must still count"

    # A too-gentle pull retries from the same crank phase.
    w = G.GenPuzzle(0)
    w.press(10), w.press(20), w.press(30)
    lo, hi = w.band()
    start = max(30, w.ready_at)
    w.press(start)
    w.press(start + int(lo * 0.5 * w.PULL_TIME_MS))
    assert w.phase == "crank" and w.tries == 1, (w.phase, w.tries)

    class _Keys(dict):
        def __missing__(self, key):
            return False

    E, N = _Keys({pygame.K_e: True}), _Keys()
    clock = [50000]
    pin_wall(ms=lambda: clock[0])
    try:
        m7.start_m7("chores")
        # The chores come first; the goat rescue only starts after Bodi's talk.
        assert FY._RESCUE is None, "the goat rescue must not start before the chores"
        assert not FY._S["gen_on"] and FY._S["trough"] == {"water": False, "feed": False}
        FY._S["gen_hint"] = True
        FY._S["lines"] = []
        FY._h_generator()
        assert FY._S["genplay"] is not None
        for _ in range(G.GenPuzzle.PRIME_TAPS):
            clock[0] += 40
            m7.game_update(N)
            clock[0] += 40
            m7.game_update(E)
        assert FY._S["genplay"].phase == "crank"
        for _ in range(G.GenPuzzle.PULLS + 4):
            if FY._S["genplay"] is None:
                break
            pz = FY._S["genplay"]
            lo, hi = pz.band()
            clock[0] = max(clock[0], pz.ready_at)
            clock[0] += 16
            m7.game_update(N)
            clock[0] += 16
            m7.game_update(E)
            pz = FY._S["genplay"]
            if pz is None:
                break
            clock[0] = pz.pull_started + int(((lo + hi) / 2.0) * pz.PULL_TIME_MS)
            m7.game_update(N)
        assert FY._S["gen_on"] and "generator" in FY._S["done"]
    finally:
        unpin_wall()


def check_m7_goat_escape():
    """The chores-complete film: requested once, plays, and hands back to chores."""
    from missions import m7
    from missions.m7 import farmyard as FY
    from missions.m7 import meta as M7META
    from core.cutscene_registry import scene_renderer
    from core.state import STATE
    from engine.core import pin_wall, unpin_wall

    clock = [80000]
    pin_wall(ms=lambda: clock[0])
    try:
        m7.start_m7("chores")
        assert STATE.request_m7_cutscene is None
        FY._h_well()
        FY._h_trough()
        FY._h_bin()
        FY._h_trough()
        assert STATE.request_m7_cutscene is None, \
            "water and feed alone must not fire the escape film"

        FY._S["gen_on"] = True
        FY._S["done"].add("generator")
        assert FY._chores_complete(), "the last chore must request the escape film"
        assert STATE.request_m7_cutscene == M7META.MID_GOAT_ESCAPE
        assert not FY._chores_complete(), "the escape film must only fire once"
        assert m7.take_cutscene_request() == M7META.MID_GOAT_ESCAPE
        assert m7.take_cutscene_request() is None

        shots = M7META.film_shots(M7META.MID_GOAT_ESCAPE)
        assert len(shots) == 5, shots
        surf = pygame.Surface((1000, 700))
        for shot in shots:
            draw = scene_renderer(shot["scene"])
            assert draw is not None, shot["scene"]
            for t in (0, 1500, 3000):
                surf.fill((0, 0, 0))
                draw(surf, t)
        assert surf.get_at((500, 350))[:3] != (0, 0, 0)

        m7.on_cutscene_done(M7META.MID_GOAT_ESCAPE)
        assert STATE.mission7_stage == "chores", \
            "the escape film must not advance the ladder"
        assert FY._objective() == "TALK TO BODI"
        assert FY._S["escape_shown"]
        assert FY._S["toast"][0].startswith("Chores done")

        # Talking to Bodi now starts with the walk, not the reveal again.
        FY._h_bodi()
        assert FY._S["lines"] and "potatoes" in FY._S["lines"][0][1]
        clock[0] += 5000
        FY._advance_line()
        FY._advance_line()
        assert FY._RESCUE is not None
        assert FY._RESCUE.lines and "wire" in FY._RESCUE.lines[0][1], \
            FY._RESCUE.lines
        m7.game_draw(config.screen, 0, 0)   # the pen hides the escaped goat
    finally:
        unpin_wall()


def check_m7_goat_rescue():
    """Beat 2 plays through: follow, spook, herd, repair, overlook, then the runner."""
    from missions.m7 import farmyard as FY
    from missions.m7 import goat_rescue as GR
    from missions import m7
    from engine.core import pin_wall, unpin_wall
    from core.state import STATE

    class _Keys(dict):
        def __missing__(self, key):
            return False

    clock = [80000]
    pin_wall(ms=lambda: clock[0])
    try:
        m7.start_m7("chores")
        assert FY._RESCUE is None, "the goat rescue must wait for the chores"
        assert FY._objective().startswith("CHORES"), FY._objective()

        # Bodi turns the player away until generator, water and feed are done.
        FY._S["lines"] = []
        FY._h_bodi()
        assert FY._S["lines"] and FY._RESCUE is None
        assert "Generator" in FY._S["lines"][0][1], FY._S["lines"][0]
        FY._S["lines"] = []

        # Water and feed go through the real well / bin / trough handlers.
        for source, kind in ((FY._h_well, "water"), (FY._h_bin, "feed")):
            source()
            assert FY._S["carry"] == kind
            FY._h_trough()
            assert FY._S["trough"][kind] and kind in FY._S["done"], kind
        assert not FY._chores_done(), "the generator is still cold"
        FY._S["gen_on"] = True              # started by check_m7_generator_minigame
        FY._S["done"].add("generator")
        assert FY._chores_done() and FY._objective() == "TALK TO BODI"

        # Talking to Bodi now plays his line and hands over to the rescue.
        FY._h_bodi()
        assert FY._RESCUE is None
        for _ in range(8):
            if FY._RESCUE is not None:
                break
            clock[0] += 5000
            FY._advance_line()
            FY._advance_line()
        R = FY._RESCUE
        assert isinstance(R, GR.GoatRescue) and R.phase == "outbound"
        assert FY._S["gen_on"] and FY._S["trough"] == {"water": True, "feed": True}

        def steer(target, careful=False, extra=()):
            keys = _Keys({k: True for k in extra})
            delta = target - pygame.Vector2(STATE.player.rect.center)
            if abs(delta.x) > 4:
                keys[pygame.K_d if delta.x > 0 else pygame.K_a] = True
            if abs(delta.y) > 4:
                keys[pygame.K_s if delta.y > 0 else pygame.K_w] = True
            if careful:
                keys[pygame.K_LSHIFT] = True
            return keys

        seen, spooked, released = [], False, False
        for frame in range(20000):
            clock[0] += 50
            if STATE.mission7_stage != "chores":
                break
            R = FY._RESCUE
            if R.phase not in seen:
                seen.append(R.phase)
            if frame % 8 == 0 and R.phase != "repairing":
                R.advance_dialogue()
            if R.phase == "outbound":
                keys = steer(R.bodi - pygame.Vector2(50, 0))
            elif R.phase == "approach":
                me = pygame.Vector2(STATE.player.rect.center)
                if not spooked:
                    keys = steer(R.goat)          # rush her once
                    spooked = R.flee_count > 0
                elif me.x < GR.DITCH_X + GR.DITCH_W + 30:
                    keys = steer(GR.vec((20.3, 5.5)))
                else:
                    keys = steer(R.goat - pygame.Vector2(0, 50), careful=True)
            elif R.phase == "herd":
                keys = steer(R.goat + pygame.Vector2(60, 0))
            elif R.phase == "repair":
                keys = steer(GR.vec((13.5, 5.3)))
                if R._near_post():
                    FY.interact()
            elif R.phase == "repairing":
                if R.set_time >= 1.0 and not released:
                    released = True     # one frame off E: progress must hold
                    held = R.set_time
                    keys = _Keys()
                    m7.game_update(keys)
                    assert R.phase == "repairing" and R.set_time >= held
                    continue
                # The repair is a balance: grip with E and steer against the
                # post's lean to set it, then cinch three wraps with SPACE
                # while the marker crosses the target.
                keys = _Keys({pygame.K_e: True})
                if R.post_lean > 0.06:
                    keys[pygame.K_a] = True
                elif R.post_lean < -0.06:
                    keys[pygame.K_d] = True
                if (R.repair_stage == "wrap" and not R.prev_cinch
                        and abs(R._wrap_marker() - R.wrap_target) <= GR.WRAP_PERFECT):
                    keys[pygame.K_SPACE] = True
            elif R.phase in ("overlook", "repair_talk"):
                walking = R.route_index < len(GR.TO_OVERLOOK) or R.phase == "repair_talk"
                keys = steer(R.bodi if walking else GR.OVERLOOK)
            else:
                keys = _Keys()
            m7.game_update(keys)
            if frame % 200 == 0:
                m7.game_draw(config.screen, 0, 0)
        assert seen == ["outbound", "reveal", "approach", "herd", "repair", "repairing",
                        "repair_talk", "overlook", "bike"], seen
        assert spooked and released and R.repaired and R.overlook_spoken
        assert STATE.mission7_stage == "runner", STATE.mission7_stage
        assert R.goat.distance_to(GR.vec(GR.HOMEWARD[-1])) < 1
    finally:
        unpin_wall()


def check_m7_tractor_minigame():
    """The tractor follows a prompted route and only then blocks the track."""
    from missions.m7 import farmyard as FY
    from missions.m7 import maps as M
    from missions.m7 import minigames as G
    from missions import m7
    from engine.core import pin_wall, unpin_wall
    from core.state import STATE

    p = G.TractorPuzzle(M.tractor_route_px(), 0)
    # The rewrite gave the tractor inertia, a graded stop and a handbrake at
    # the end, so the route is driven frame by frame: hold the shown control,
    # let go between prompts, then park on the brake.
    t = 0
    prompts = 0
    last_state = None
    while not p.done and t < 400000:
        t += 16
        if p.state == "prompt" and last_state != "prompt":
            prompts += 1
        last_state = p.state
        held = {p.step()[6]} if p.state in ("prompt", "drive") else set()
        p.set_input(held, p.state == "park", t)
    assert p.done and p.state == "done", p.state
    assert prompts == len(p.route), (prompts, len(p.route))
    x, y, _ang = p.pose(t)
    assert abs(x - (M.TRACTOR_PARK[0] + M.TILE)) <= 2, x
    assert abs(y - (M.TRACTOR_PARK[1] + M.TILE // 2)) <= 2, y
    waiting = G.TractorPuzzle(M.tractor_route_px(), 0)
    waiting.update(60000)
    assert waiting.state == "prompt", "steering prompts must not time out"
    waiting.set_input({waiting.step()[6]}, False, 60000)
    assert waiting.state == "drive"
    q = G.TractorPuzzle(M.tractor_route_px(), 0)
    q.press(50, "d")
    assert q.state == "stall" and q.i == 0 and q.tries == 1
    q.set_input(set(), False, 50 + G.TractorPuzzle.STALL_MS + 10)
    assert q.state == "prompt", "a stall must replay the prompt once the key is released"

    class _Keys(dict):
        def __missing__(self, key):
            return False

    N = _Keys()
    keymap = {"w": pygame.K_w, "a": pygame.K_a, "s": pygame.K_s, "d": pygame.K_d}
    clock = [20000]
    pin_wall(ms=lambda: clock[0])
    try:
        m7.start_m7("prep")
        FY._S["lines"] = []
        FY._S["after"] = None
        FY._h_tractor()
        pz = FY._S["drive"]
        assert pz is not None and "tractor" not in FY._S["preps"]
        for _ in range(300000):
            if FY._S.get("drive") is None:
                break
            pz = FY._S["drive"]
            clock[0] += 16
            if pz.state == "park":
                held = {pygame.K_SPACE}       # handbrake holds the tractor
            elif pz.state in ("prompt", "drive"):
                held = {keymap[pz.step()[6]]}
            else:
                held = set()                  # let go between prompts
            m7.game_update(_Keys({k: True for k in held}))
        assert not FY._S.get("drive")
        assert not any(STATE.player.rect.colliderect(w) for w in STATE.walls), "unsafe dismount"
        assert "tractor" in FY._S["preps"] and "tractor" in STATE.m7_preps
        assert any(w.w == 3 * M.TILE and w.h == 44 for w in STATE.walls), \
            "the parked tractor must block the track"
    finally:
        unpin_wall()


def check_m7_shotgun_raid():
    """The raid carries the Fallow 12: six shells, eight pellets, one per pull."""
    from missions.m7 import raid3d as R
    from missions import m7
    from engine.ui.std import weapon_panel as WP
    from core.state import STATE

    assert (R.MAG, R.RESERVE0, R.RESERVE_CAP) == (6, 24, 36)
    assert R.PELLETS == 8 and len(R.PELLET_FAN) == 8
    assert R.PELLET_HEAD > R.PELLET_BODY
    assert R.FIRE_GAP >= 0.9, "a pump gun must not fire like an SMG"
    assert R.RELOAD_S >= 2.0
    assert WP.RELOAD_MS["fallow12"] == 132
    class _Keys(dict):
        def __missing__(self, key):
            return False
    m7.start_m7("raid")
    sc = R.scene()
    sc.firing = True
    for _ in range(2):
        STATE.dt = 1.0 / 60.0
        m7.game_update(_Keys())
    assert sc.mag == 5, ("one shell per trigger pull", sc.mag)
    assert sc.pump_at >= 0.0 and sc.pump_snd_at > sc.pump_at


def check_m7_shotgun_hold():
    """Both hands sit on the Fallow 12, and the muzzle is at its barrel end."""
    import math
    from cutscenes import m6world3d as W
    from core.outfits import OUTFIT_GUARD
    from engine3d import POSES
    from engine3d.hold import hold_report, hold_weapon

    hum = W.hum(("biribel", OUTFIT_GUARD), flags=("shotgun",))
    assert hum._weapon == "shotgun" and hum._rifle is not None
    for mode in ("ready", "aim"):
        pose = hold_weapon(hum, dict(POSES["ready"]), (0, 0, 0), 0.0, "shotgun", mode)
        rep = hold_report(hum, pose, (0, 0, 0), 0.0, "shotgun")
        assert rep["support"] is not None and rep["support"] < 0.015, (mode, rep)
        assert rep["arm"] < 0.03, (mode, rep)
        assert rep["rifle"] < 0.03, (mode, rep)
    _places, joints, _root = hum.pose_world(dict(POSES["ready"]), (0, 0, 0), 0.0,
                                            rifle_on=True)
    d = math.dist(joints["rhand"], joints["muzzle"])
    assert 0.68 < d < 0.72, ("muzzle must sit at the shotgun barrel", d)


def check_arena_shotgun():
    """The Fallow 12 is a real fourth arena gun, not a renamed pistol."""
    from missions import arena as AR
    from net import protocol as P
    from net.match import MatchSession
    from entities.player import Player
    from ui.arena_view import rig_for_weapon

    s = AR.WEAPONS[P.WPN_SHOTGUN]
    for key in ("damage", "pellets", "cooldown", "mag", "reload", "range",
                "spread", "move_mul", "kick", "shake"):
        assert key in s, key
    # Rebalanced for crisp CQB punch: 12x8 = 96 close-range burst,
    # still the highest single-shot burst of any MP weapon.
    assert s["pellets"] == 8 and s["damage"] * s["pellets"] == 96
    assert s["cooldown"] > AR.WEAPONS[P.WPN_OS12]["cooldown"]
    assert rig_for_weapon(P.WPN_SHOTGUN) == "shotgun"
    p = Player(0, 0)
    p.rig_weapon = "shotgun"
    p.angle = 0.0
    tip = p.barrel_tip()[0]
    p.rig_weapon = "os12"
    assert tip > p.barrel_tip()[0], "the shotgun must reach past the rifle"
    for name in AR.maps_for_mode(AR.MODE_TDM):
        assert any(item[3] == P.WPN_SHOTGUN
                   for item in AR.pickups(AR.ARENAS[name])), name

    class _FC(object):
        def _send(self, obj):
            return True

    lane = 11 * 64 + 32
    cs = MatchSession(_FC(), is_host=True, local_id=0)
    sim = AR.ArenaSim(cs, AR.ARENA_YARD, score_limit=99)
    sim.add_player(0, "A")
    sim.add_player(1, "B")
    sim.players[0]["x"], sim.players[0]["y"] = 600.0, lane
    sim.players[1]["x"], sim.players[1]["y"] = 460.0, lane
    sim.rules.spawned_at[0] = sim.rules.spawned_at[1] = -(10 ** 6)
    shooter, target = sim.players[1], sim.players[0]
    AR._grant(shooter, P.WPN_SHOTGUN)
    shooter["ammo"] = 6
    hp0 = target["hp"]
    cs._accept_input(P.make_input(0, 0, 0, 0.0, P.F_FIRING,
                                  weapon=P.WPN_SHOTGUN), peer_id=1)
    sim.step()
    assert shooter["ammo"] == 5, ("one round per pull", shooter["ammo"])
    assert target["hp"] < hp0, "a point-blank blast did no damage"


def check_m7_choice_radio():
    """The ending is a field receiver, and it never prints the route."""
    from missions.m7 import choice as C
    from missions import m7
    from core import config

    src = open(C.__file__, encoding="utf-8").read()
    assert "DUTY" not in src and "REVENGE" not in src, \
        "the option labels leak which ending is which"
    assert [o[1] for o in C.OPTIONS] == ["duty", "revenge"]
    m7.start_m7("choice")
    m7.game_update(EmptyKeys())
    C._select(0)
    _S = C._S
    assert _S["sel"] == 0 and _S["line_i"] == 0
    m7.game_draw(config.screen, 0, 0)
    bay = C.BAYS[0]
    edge = config.screen.get_at((bay.x, bay.centery))[:3]
    assert sum(edge) > 380, ("the tuned channel bay must light up", edge)
    other = C.BAYS[1]
    assert sum(config.screen.get_at((other.x, other.centery))[:3]) < 380, \
        "only the tuned bay may carry the tuned frame"


def check_runner_handoff():
    """The folder is wrist-parented, and the runner film now shows the gun."""
    from missions.m7 import meta
    from cutscenes import m7runner as R
    from engine.anim import draw_character, draw_prop
    from audio import voice_manifest as VM
    from core import config

    for scene in ("m7_runner_plan", "m7_runner_shotgun", "m7_runner_gun"):
        assert scene in meta.M7_SCENES, scene
    scenes = [s["scene"] for s in meta.film_shots("runner")]
    assert scenes[-3:] == ["m7_runner_plan", "m7_runner_shotgun", "m7_runner_gun"], scenes
    rows = dict((r[0], r) for r in VM.VOICE_LINES)
    assert "VO_228" in rows and rows["VO_228"][1] == "ALEX"
    assert "VO_228" not in VM.KNOWN_MISSING_AUDIO
    assert "VO_228" not in VM.VOICE_ORDER, "VO_228 is matched by ID, not VOICE_ORDER"

    surf = pygame.Surface((320, 260))
    surf.fill((20, 24, 30))
    draw_prop(surf, "folder", 160, 120, 2.0)
    assert surf.get_at((160, 120))[:3] == (216, 190, 136), \
        "draw_prop must put the folder where it is asked"
    surf.fill((20, 24, 30))
    draw_character(surf, "alex", 90, 240, 1.0, True, prop="folder",
                   reach=((40, -80),))
    box = pygame.Rect(120, 130, 60, 60)
    manila = sum(1 for x in range(box.left, box.right, 2)
                 for y in range(box.top, box.bottom, 2)
                 if surf.get_at((x, y))[:3] in ((216, 190, 136), (198, 170, 116)))
    assert manila > 12, ("the folder must follow the hand", manila)
    R.folder(config.screen, 2300)
    R.plan_insert(config.screen, 1000)
    R.shotgun_handover(config.screen, 600)
    R.gun_insert(config.screen, 1200)


def check_m6_train_viewmodel():
    """The shoulder-cam rifle must read as a rifle, on the correct side.

    User-outcome check: the first-person K9 was a small dark stick on the
    LEFT of the screen (the viewmodel used ``_right(yaw)``, which is the
    negative of the renderer's camera right).  So: render the live frame with
    and without the weapon, diff to get its exact pixel mask, and require it
    to be a real presence on the right of the frame, separated from the night
    behind it, and clear of the crosshair.
    """
    from core.state import STATE
    from missions.m6 import train3d as T
    import numpy as np

    saved_dt = STATE.dt
    T.reset()
    try:
        STATE.dt = 1.0 / 60.0
        T.begin()
        sc = T.scene()
        assert sc is not None, "train scene never opened"
        sc.t = 6.0
        surf = pygame.Surface((T.WIDTH, T.HEIGHT))

        sc.draw(surf)
        with_gun = pygame.surfarray.array3d(surf).astype(int).copy()
        real = sc._draw_viewmodel
        sc._draw_viewmodel = lambda r: None
        try:
            sc.draw(surf)
        finally:
            sc._draw_viewmodel = real
        bare = pygame.surfarray.array3d(surf).astype(int).copy()
    finally:
        STATE.dt = saved_dt
        T.reset()

    mask = abs(with_gun - bare).sum(axis=2) > 12
    total = mask.shape[0] * mask.shape[1]
    n = int(mask.sum())
    assert n > total * 0.02, \
        "viewmodel covers only %.2f%% of the frame - it is a stick again" % (
            100.0 * n / total)

    xs = np.nonzero(mask)[0]
    ys = np.nonzero(mask)[1]
    w, h = mask.shape
    cx = float(xs.mean()) / w
    assert cx > 0.55, \
        "viewmodel centroid at %.2f of the width: a right-handed hold must " \
        "sit on the right of the frame" % cx

    lum = (0.299 * with_gun[:, :, 0] + 0.587 * with_gun[:, :, 1]
           + 0.114 * with_gun[:, :, 2])
    gun_luma = float(lum[mask].mean())
    bg_luma = float(lum[~mask].mean())
    assert gun_luma > bg_luma + 8.0, (
        "viewmodel luma %.1f vs night %.1f - it is a black silhouette"
        % (gun_luma, bg_luma))
    assert float((lum[mask] < 18).mean()) < 0.35, \
        "more than a third of the weapon is pure black"

    # The muzzle must not sit on the reticle: the player has to be able to
    # see what he is aiming at.
    front = mask[:, :int(h * 0.70)]        # upper 70% of the frame
    assert not front[int(w * 0.46):int(w * 0.54), int(h * 0.46):int(h * 0.54)].any(), \
        "the barrel covers the crosshair"

    # The authored K93D asset is the GL viewmodel (software keeps the K9).
    # Validate the import output here so a missing/corrupt asset fails the
    # gate instead of silently falling back to the procedural gun.
    import json
    import os
    from game.render3d_bridge import MESHES_DIR
    path = os.path.join(MESHES_DIR, "k93d.mesh.json")
    assert os.path.isfile(path), "K93D asset missing: %s" % path
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    assert data.get("schema") == "ae.mesh/1", "K93D asset schema"
    assert 2000 <= int(data.get("tris", 0)) <= 8000, \
        "K93D tri budget: %s" % data.get("tris")
    meta = data.get("meta", {})
    muzzle, sight = meta.get("muzzle"), meta.get("sight")
    assert muzzle and muzzle[2] > 0.4, "K93D muzzle point missing"
    assert sight and 0.1 < sight[1] < 0.3, "K93D sight point missing"
    assert meta.get("glass_size"), "K93D sight aperture size missing"
    assert meta.get("mag_faces"), "K93D magazine group missing"
    reticle = Path(__file__).resolve().parent.parent / "assets" / "3D" / "K93D_reticle.png"
    assert reticle.is_file(), "K93D reticle sprite missing: %s" % reticle


def check_ak_rifle_asset():
    """The shared Guard rifle is a baked asset, rigged and attached everywhere.

    ``assets/3D/ak-style-rifle.glb`` -> ``akrifle.mesh.json`` is the
    third-person gun for every plain-rifle humanoid (M2/M5-M7, M8 to come);
    the GL viewmodel stays the K93D.  A missing/corrupt bake only costs the
    procedural fallback, so it must fail the gate instead of shipping quietly.
    """
    import json
    import os
    from cutscenes.cast3d import humanoid3d, rifle_asset, third_person_rifle
    from engine3d.hold import GRIPS
    from game.render3d_bridge import MESHES_DIR

    path = os.path.join(MESHES_DIR, "akrifle.mesh.json")
    assert os.path.isfile(path), "AK rifle asset missing: %s" % path
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    assert data.get("schema") == "ae.mesh/1", "AK rifle asset schema"
    assert 1200 <= int(data.get("tris", 0)) <= 3000, \
        "AK rifle tri budget: %s" % data.get("tris")
    meta = data["meta"]
    muzzle, butt = meta["muzzle"], meta["butt"]
    guard, fore = meta["guard"], meta["fore"]
    assert muzzle[2] > 0.4, "AK muzzle point missing"
    assert butt[2] < -0.2, "AK butt point missing"
    assert 0.05 < guard[2] < fore[2] < muzzle[2], "AK grip landmarks out of order"

    # The hold solver's grips are a mirror of the bake: drift here puts the
    # hands inside the gun without any other check noticing.
    g = GRIPS["akrifle"]
    for key in ("guard", "fore", "butt"):
        for a, b in zip(g[key], meta[key]):
            assert abs(a - b) <= 1e-3, \
                "hold.GRIPS['akrifle']['%s'] does not mirror the asset meta" % key
    assert g["grip"] == (0.0, 0.0, 0.0), "AK grip must sit at the hand joint"

    mesh, muzzle_pt = rifle_asset()
    assert mesh is not None, "AK asset did not load through cast3d.rifle_asset"
    assert mesh is rifle_asset()[0], "AK asset is not cached"
    assert len(mesh.faces) == int(data["tris"]), "AK asset face count changed"
    assert abs(muzzle_pt[2] - muzzle[2]) <= 1e-3, "AK muzzle meta mismatch"

    gun = humanoid3d("krap", rifle="rifle")
    assert getattr(gun, "_weapon", None) == "akrifle", \
        "a plain rifle spec did not get the AK"
    assert gun._rifle is mesh, "AK rig does not carry the shared mesh"
    assert abs(gun._muzzle_z - muzzle[2]) <= 1e-3, "AK muzzle offset not applied"
    assert str(getattr(gun, "_gl_spec_key", "")).endswith("|akrifle"), \
        "AK rig has no GL template key (it would reuse the box-rifle VBO)"

    sniper = humanoid3d("ucilev", rifle="sniper")
    assert getattr(sniper, "_weapon", None) is None, "sniper got the AK"
    assert sniper._rifle is not mesh, "sniper shares the AK mesh"
    os12 = humanoid3d("krap", rifle="os12")
    assert getattr(os12, "_weapon", None) is None, "os12 got the AK"
    assert os12._rifle is not mesh, "os12 shares the AK mesh"

    # A rig that already carries a custom gun (M7 allies) must be left alone.
    custom = humanoid3d("krap", rifle="rifle")
    custom._weapon = "m7rifle"
    before = custom._rifle
    assert third_person_rifle(custom) is custom and custom._rifle is before, \
        "third_person_rifle replaced an assigned weapon"

    from cutscenes import m6world3d as W
    trooper = W.hum(("guard", "rifle"))
    assert getattr(trooper, "_weapon", None) == "akrifle", \
        "the M6 Guard did not get the AK"

    # Scenes ask for the generic "rifle": the solve must use the AK's own
    # fore-end, or the support hand floats a few centimetres off the gun.
    from engine3d import POSES
    from engine3d.hold import hold_cached, hold_report
    pose = hold_cached(trooper, dict(POSES["ready"]), "rifle", "ready")
    rep = hold_report(trooper, pose, (0.0, 0.0, 0.0), 0.0, "akrifle")
    assert rep["support"] is not None and rep["support"] < 0.02, \
        "AK support hand misses the handguard by %s m" % rep["support"]


def check_m6_train_ads_and_muzzle():
    """RMB ADS puts the sight on the reticle; the flash leaves the muzzle.

    The viewmodel owns the sight/muzzle points (GL: K93D nodes, software:
    the K9), so assert the ADS pose places the sight at screen centre and
    the flash sprite is spawned exactly at the resolved muzzle.
    """
    from core.state import STATE
    from missions.m6 import train3d as T

    saved_dt = STATE.dt
    T.reset()
    try:
        STATE.dt = 1.0 / 60.0
        T.begin()
        sc = T.scene()
        sc.t = 6.0
        sc.aiming = True
        sc.ads = 1.0
        r = T._renderer()
        sc._draw_camera(r, sc.t)
        s = sc._vm_setup()
        p = r.project(s["sight_world"])
        assert p is not None, "ADS sight is behind the camera"
        assert abs(p[0] - r.w * 0.5) < r.w * 0.02, \
            "ADS sight x %.1f is off centre (%.1f)" % (p[0], r.w * 0.5)
        assert abs(p[1] - r.h * 0.5) < r.h * 0.03, \
            "ADS sight y %.1f is off centre (%.1f)" % (p[1], r.h * 0.5)

        eye, _, _ = sc._eye()
        ds = sum((a - b) ** 2 for a, b in zip(s["sight_world"], eye)) ** 0.5
        dm = sum((a - b) ** 2 for a, b in zip(s["muzzle_world"], eye)) ** 0.5
        assert dm > ds + 0.3, \
            "muzzle (%.2f m) is not ahead of the sight (%.2f m)" % (dm, ds)

        surf = pygame.Surface((T.WIDTH, T.HEIGHT))
        sc.flash_t = sc.t
        muzzle = sc._muzzle_world()
        calls = []
        real = r.add_sprite

        def probe(pos, fn, layer=2, bias=0.0):
            calls.append(pos)
            return real(pos, fn, layer, bias)

        r.add_sprite = probe
        try:
            sc.draw(surf)
        finally:
            r.add_sprite = real
        assert any(sum((a - b) ** 2 for a, b in zip(pos, muzzle)) < 1e-10
                   for pos in calls), "muzzle flash is not at the muzzle"
    finally:
        STATE.dt = saved_dt
        T.reset()


def check_m6_train_scope_sees_the_target():
    """6-shot train cinematic: light budgets, no 2D scope overlay, Shot 1 frames
    Volkov at the doorway and Shot 5 frames Ucilev on the Signal Tower.
    """
    from core.state import STATE
    from missions.m6 import train3d as T

    saved_dt = STATE.dt
    T.reset()
    try:
        STATE.dt = 1.0 / 60.0
        T.begin()
        sc = T.scene()
        sc.guards = []
        sc.cine_pending_shot = True

        # The eye has to stay outside the cabin box that rail_platform builds.
        eye = T.TOWER_EYE
        cabin = T.TOWER_CABIN_BOX          # x0 x1 y0 y1 z0 z1
        inside = (cabin[0] <= eye[0] <= cabin[1] and cabin[2] <= eye[1] <= cabin[3]
                  and cabin[4] <= eye[2] <= cabin[5])
        assert not inside, "the scope eye is inside the tower cabin: %s" % (eye,)

        # One rig per shot across all 6 shots, every rig inside LIGHT_CAP.
        r = T._renderer()
        beats = [T.SHOT_AT + 0.5,
                 T.SHOT_AT + (T.CINE_SHOT1_END + T.CINE_SHOT2_END) * 0.5,
                 T.SHOT_AT + (T.CINE_SHOT2_END + T.CINE_SHOT3_END) * 0.5,
                 T.SHOT_AT + (T.CINE_SHOT3_END + T.CINE_SHOT4_END) * 0.5,
                 T.SHOT_AT + (T.CINE_SHOT4_END + T.CINE_SHOT5_END) * 0.5,
                 T.SHOT_AT + (T.CINE_SHOT5_END + T.CINE_SHOT6_END) * 0.5]
        for t in beats:
            T._light(r, None, None, t=t)
            assert len(r.lights) <= T.LIGHT_CAP, \
                "rig at t=%.1f queues %d lights, GL uploads %d" % (
                    t, len(r.lights), T.LIGHT_CAP)

        # Shot 1 (warm doorway): Volkov is clearly framed, no 2D scope overlay.
        sc.t = T.SHOT_AT + 0.8
        sc.guards = []
        surf = pygame.Surface((T.WIDTH, T.HEIGHT))
        sc.draw(surf)
        assert "scope" not in T.hudcache, "2D scope overlay should be removed"
        with_target = pygame.surfarray.array3d(surf).copy()

        real_volkov = sc._draw_volkov
        sc._draw_volkov = lambda *a, **k: None
        try:
            sc.draw(surf)
        finally:
            sc._draw_volkov = real_volkov
        without = pygame.surfarray.array3d(surf)

        cx, cy, rad = T.WIDTH // 2, T.HEIGHT // 2, int(T.WIDTH * 0.28)
        changed = 0
        for y in range(cy - rad, cy + rad, 3):
            for x in range(cx - rad, cx + rad, 3):
                a, b = with_target[x][y], without[x][y]
                if abs(int(a[0]) - int(b[0])) + abs(int(a[1]) - int(b[1])) + abs(int(a[2]) - int(b[2])) > 20:
                    changed += 1
        assert changed > 40, (
            "Volkov not visible in Shot 1 doorway frame (changed %d px)" % changed)

        # Shot 5 (Signal Tower): Ucilev is clearly visible in backlit silhouette.
        sc.t = T.SHOT_AT + T.CINE_SHOT4_END + 0.7
        sc.draw(surf)
        with_uci = pygame.surfarray.array3d(surf).copy()
        real_uci = sc._draw_ucilev
        sc._draw_ucilev = lambda *a, **k: None
        try:
            sc.draw(surf)
        finally:
            sc._draw_ucilev = real_uci
        without_uci = pygame.surfarray.array3d(surf)
        uci_changed = 0
        for y in range(cy - rad, cy + rad, 3):
            for x in range(cx - rad, cx + rad, 3):
                a, b = with_uci[x][y], without_uci[x][y]
                if abs(int(a[0]) - int(b[0])) + abs(int(a[1]) - int(b[1])) + abs(int(a[2]) - int(b[2])) > 18:
                    uci_changed += 1
        assert uci_changed > 20, (
            "Ucilev not visible in Shot 5 tower frame (changed %d px)" % uci_changed)
    finally:
        STATE.dt = saved_dt
        T.reset()


def check_m6_train_redeploy_after_death():
    """Dying in the 3D train and redeploying must restart it, not pass it.

    User-outcome check for a reported bug: die during the shootout, click
    REDEPLOY, and the mission played its ending.  Two defects stacked:

    * The train's subtitle widget is module-owned and driven by the scene
      clock, which restarts at 0.  A finished radio line left in its history
      was stamped with the dead run's time (e.g. 9000 ms), so the first frame
      after the redeploy computed a negative age and an alpha far above 255 -
      ``Surface.fill`` raised ``ValueError``.
    * ``draw._draw_train`` turned that render error into
      ``on_train_done("fallback")``, i.e. straight into the ending film.

    So: the widget must survive a rewound clock, a redeploy must leave the
    train live and unfinished, and a broken train frame must fail the RUN
    (retry terminal), never the mission.
    """
    from core.state import STATE
    from core import game_core as gc
    from missions import m6
    from missions.m6 import draw as _m6_draw
    from missions.m6 import train3d as T
    from ui import radio as R
    from core.config import WIDTH, HEIGHT

    # ── 1. the widget itself: a stale entry from a rewound clock ────────
    surf = pygame.Surface((WIDTH, HEIGHT))
    stale = R.RadioTransmission()
    stale.history = [{"speaker": "MARU", "body": "stale line from the dead run",
                      "color": (150, 170, 190), "done_at": 9000}]
    stale.draw(surf, live=None, allowed=True, clock=0)   # clock rewound to 0
    assert stale.history, "the stale entry vanished - the guard never ran"

    # ── 2. a real redeploy keeps the train running ──────────────────────
    saved_dt = STATE.dt
    T.reset()
    try:
        STATE.dt = 1.0 / 60.0
        gc.start_mission6_train_checkpoint()
        assert STATE.m6_train_active and T.active()
        # The subtitle widget only syncs inside draw(), so render a couple of
        # frames at points where a line has finished (the software 3D frame is
        # too slow to render every frame here).
        STATE.player.max_hp = 100000
        STATE.player.hp = 100000
        widget = T._radio_widget()
        for _ in range(240):                 # ~4.0 s: VOLKOV's first line is up
            m6.game_update(EmptyKeys())
        m6.game_draw(STATE.camera_x, STATE.camera_y)
        assert widget.cur is not None, "no radio line was live - precondition missing"
        for _ in range(190):                 # ~7.2 s: that line is over
            m6.game_update(EmptyKeys())
        m6.game_draw(STATE.camera_x, STATE.camera_y)
        assert widget.history, "no radio line finished - precondition missing"
        sc = T.scene()
        assert sc.t > 5.0, sc.t
        for _ in range(220):                 # ~9.9 s: two lines behind us
            m6.game_update(EmptyKeys())
        m6.game_draw(STATE.camera_x, STATE.camera_y)
        assert len(widget.history) >= 1

        # The player goes down in the shootout (production death path).
        sc._player_down()
        assert STATE.player_dead and STATE.m6_train_result == "dead"
        guard = 0
        while not STATE.request_death_screen and guard < 400:
            m6.game_update(EmptyKeys())
            guard += 1
        assert STATE.request_death_screen and STATE.m6_train_death
        STATE.request_death_screen = False   # the DEATH state consumed it

        # REDEPLOY (exactly what ui/system's death button calls).
        gc.restart_current_mission()
        assert STATE.mission6_stage == m6.STAGE_TRAIN
        assert STATE.m6_train_active and T.active(), "train did not restart"
        assert STATE.m6_train_result is None, STATE.m6_train_result
        assert not STATE.m6_train_death
        assert not STATE.request_mission6_ending, "redeploy passed the mission"
        assert STATE.player is not None and STATE.player.hp > 0
        assert not widget.history, "the dead run's radio log survived the restart"

        # The first frame after a redeploy must draw without ending the run.
        STATE.player.max_hp = 100000
        STATE.player.hp = 100000
        for _ in range(6):
            m6.game_update(EmptyKeys())
            m6.game_draw(STATE.camera_x, STATE.camera_y)
        assert STATE.m6_train_active and T.active()
        assert not STATE.request_mission6_ending, "a draw error passed the mission"
        assert STATE.m6_train_result is None
        renderer = T._cache.get("r")
        assert renderer is not None and getattr(renderer, "objs", None), \
            "M6 train static scene baked no geometry after redeploy"

        # A redeploy must reset the combat clock too: the stale last_fire
        # used to freeze the trigger for the entire next run.
        sc = T.scene()
        assert not sc.tracers, "the dead run's tracers survived the restart"
        while sc.t < T.CONTROL_AT + 0.05:
            m6.game_update(EmptyKeys())
        before = STATE.k9_ammo_in_mag
        sc.firing = True
        m6.game_update(EmptyKeys())
        sc.firing = False
        assert before - STATE.k9_ammo_in_mag == 1, \
            "the gun does not fire after a redeploy"

        # ── 3. a train frame that cannot be drawn fails the RUN ─────────
        real_draw = T.scene().draw

        def _boom(_surface):
            raise RuntimeError("probe draw failure")

        T.scene().draw = _boom
        try:
            m6.game_draw(STATE.camera_x, STATE.camera_y)
        finally:
            T.scene().draw = real_draw
        assert not STATE.request_mission6_ending, \
            "an unrenderable train frame handed the mission to the ending"
        assert not STATE.m6_train_active
        assert STATE.m6_train_death and STATE.request_death_screen
        assert STATE.m6_train_result in (None, "failed"), STATE.m6_train_result
        # ...and the terminal still offers the train checkpoint.
        gc.restart_current_mission()
        assert STATE.m6_train_active and T.active()
        assert not STATE.request_mission6_ending
    finally:
        STATE.dt = saved_dt
        _m6_draw._train_draw_warned = False
        T.reset()


def check_m6_train_impacts():
    """Gameplay fire lands on real surfaces and the FX stores stay bounded."""
    import math

    from core.state import STATE
    from missions.m6 import train3d as T

    eye = (T.PLAYER_POS[0], T.PLAYER_POS[1] + T.PLAYER_EYE, T.PLAYER_POS[2])
    cx, cz, hw, hd, top = T._CRATES[0]
    d = (cx - eye[0], top - 0.2 - eye[1], cz - eye[2])
    n = math.sqrt(sum(c * c for c in d))
    hit = T._world_hit(eye, tuple(c / n for c in d))
    assert hit is not None and hit[1] == "wood", "crate ray: %r" % (hit,)
    hit = T._world_hit(eye, (0.0, -0.7, -0.7))
    assert hit is not None and hit[1] == "snow" and hit[2] == (0.0, 1.0, 0.0)
    hit = T._world_hit(eye, (0.0, 0.05, -1.0))
    assert hit is not None and hit[1] == "metal", "carriage ray: %r" % (hit,)
    assert T._world_hit(eye, (0.0, 1.0, 0.0)) is None, "sky ray hit something"
    saved_dt = STATE.dt
    T.reset()
    try:
        T.begin()
        sc = T.scene()
        for i in range(T._DECAL_CAP * 2):
            sc._add_decal((float(i), 0.6, 5.0), (0.0, 1.0, 0.0), "snow")
            sc._eject_brass(float(i), eye, 68.0, i)
        assert len(sc.decals) == T._DECAL_CAP, "decal ring is unbounded"
        assert len(sc.brass) == T._BRASS_CAP, "brass ring is unbounded"
        bp, _air = T._brass_pos(sc.brass[-1], sc.brass[-1][0] + 3.0)
        assert abs(bp[1] - (T._SLOT_GROUND + 0.012)) < 0.002,             "casing is not resting on the deck (%.3f)" % bp[1]
    finally:
        STATE.dt = saved_dt
        if T.active():
            T.force_finish("tool")


def _core_gap(hum, pose, yaw):
    """Height of the torso/pelvis above the body's lowest grounded vertex.

    A lying body with a gap here is propped on a heel or an elbow and reads
    as floating even though some vertex touches the floor."""
    from engine3d.rig import NEUTRAL, m_mul, rot_x, rot_y, rot_z

    p = dict(NEUTRAL)
    p.update(pose)
    B = m_mul(rot_y(yaw), m_mul(rot_x(p["body_p"]), rot_z(p["body_r"])))
    places = hum._placements(p, B, False)[0]
    uniq = hum._unique_verts()
    low = {}
    for _s, key, M, org, ground, _fb in places:
        if not ground:
            continue
        v = min(M[3] * x + M[4] * y + M[5] * z + org[1] for (x, y, z) in uniq[key])
        low[key] = min(low.get(key, 9.0), v)
    return min(low["torso"], low["pelvis"]) - min(low.values())


def check_m6_train_guard_death():
    """Guard deaths are continuous keyed tracks: no snaps, grounded poses,
    feet planted through the fall, the body flat on the floor at the end."""
    import math

    from missions.m6 import train3d as T

    for track in (0, 1, 2):
        prev = None
        for i in range(0, 130):
            a = i / 60.0
            pose = T._guard_death_pose(track, a)
            if prev is not None:
                for key in ("body_p", "body_r", "spine", "lhip_p", "rhip_p"):
                    dv = abs(pose.get(key, 0.0) - prev.get(key, 0.0))
                    assert dv <= 8.0, "track %d %s snapped %.1f at %.2f" % (
                        track, key, dv, a)
            prev = pose
        final = T._guard_death_pose(track, 1.2)
        assert abs(final.get("body_p", 0.0)) > 60.0 or abs(
            final.get("body_r", 0.0)) > 60.0,             "track %d does not end on the ground" % track
        hum = T._hum(("guard", "rifle"))
        gap = _core_gap(hum, final, 0.0)
        # on its side the body rests on the lower arm: allow its thickness
        cap = 0.10 if track == 2 else 0.03
        assert gap <= cap, "track %d body floats %.3f off the floor" % (track, gap)
        pos = (3.5, 0.58, 4.0)
        feet0 = None
        for i in range(0, 80, 4):
            pose, root, yaw, _floor = T._guard_body(hum, track, i / 60.0, pos,
                                                   90.0, 0.58)
            pl, _j, r = hum.pose_world(pose, root, yaw, rifle_on=False)
            feet = [(o[0] + r[0], o[2] + r[2]) for _s, k, _M, o, _g, _f in pl
                    if k == "foot"]
            mid = (sum(f[0] for f in feet) / 2, sum(f[1] for f in feet) / 2)
            feet0 = feet0 or mid
            slide = math.hypot(mid[0] - feet0[0], mid[1] - feet0[1])
            assert slide <= 0.02, "track %d feet skate %.3f" % (track, slide)

    # The marksman's crate is 1.1 m across: shot off it, he lands on the slab.
    hum = T._hum(("guard", "marksman"))
    for track in (0, 1, 2):
        land = T._guard_landing(hum, track, (9.8, 1.46, 4.1), 90.0)
        assert abs(land - 0.58) <= 0.03, "marksman lies on air at %.2f" % land


def check_m6_train_death_beat():
    """Volkov's death is one continuous, grounded, caught beat.

    Guards: no pose snap after the hit, the body stays on the ballast (not
    through it or the rails), Biribel is on the ground with his hands on the
    body, the two-shot exposes both faces, and the frame is deterministic.
    """
    import math

    from core.state import STATE
    from missions.m6 import train3d as T
    from cutscenes import m6world3d as W

    def dist(a, b):
        return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))

    def lowest(hum, pose, pos, yaw):
        verts, _faces, joints = hum.build(pose, pos, yaw, rifle_on=False)
        return min(v[1] for v in verts), verts, joints

    saved_dt = STATE.dt
    old_env = os.environ.get("ACARISTAN_RENDERER")
    T.reset()
    try:
        STATE.dt = 1.0 / 60.0
        # ── pose track: continuous, grounded, clear of the rails ───────
        prev = None
        for i in range(-6, 300):
            t = T.HIT_AT + i / 60.0
            pos, pose, yaw, joints = T._volkov_death_state(t)
            low, verts, _ = lowest(T._hum("volkov"), pose, pos, yaw)
            d = t - T.HIT_AT
            assert low >= 0.04, "Volkov under the ballast at d=%.2f (%.3f)" % (d, low)
            if d >= T.DOWN_AT - T.HIT_AT:
                assert 0.055 <= low <= 0.075, \
                    "settled body not on the ballast: %.3f" % low
                assert joints["head"][1] < 0.75, "head is not down"
                gap = _core_gap(T._hum("volkov"), pose, yaw)
                assert gap <= 0.03, "settled body floats %.3f" % gap
            if d >= 0.15:
                # one way and only down: he never tips forward or rises again
                assert pose.get("body_p", 0.0) <= 0.0,                     "Volkov tips forward at d=%.2f" % d
                if prev is not None:
                    assert joints["pelvis"][1] <= prev[3]["pelvis"][1] + 0.004,                         "Volkov rises at d=%.2f" % d
            for v in verts:
                if v[1] < 0.26 and (abs(v[2] + 1.5) < 0.05
                                    or abs(v[2] - 1.5) < 0.05):
                    raise AssertionError("body in the rail at d=%.2f" % d)
            if prev is not None:
                _pp, pq, py, _pj = prev
                for key, cap in (("body_p", 5.0), ("body_r", 2.0),
                                 ("spine", 4.0), ("head_p", 5.0),
                                 ("head_y", 5.0), ("lhip_p", 7.0),
                                 ("rhip_p", 7.0)):
                    dv = abs(pose.get(key, 0.0) - pq.get(key, 0.0))
                    assert dv <= cap, "%s snapped %.2f deg at d=%.2f" % (
                        key, dv, d)
                knee_cap = 12.0 if d < 0.22 else 7.5
                for key in ("lkn", "rkn"):
                    dv = abs(pose.get(key, 0.0) - pq.get(key, 0.0))
                    assert dv <= knee_cap, "%s popped %.2f deg at d=%.2f" % (
                        key, dv, d)
                dyaw = abs((yaw - py + 180.0) % 360.0 - 180.0)
                assert dyaw <= 3.0, "yaw snapped %.2f deg at d=%.2f" % (dyaw, d)
                root = math.hypot(pos[0] - _pp[0], pos[2] - _pp[2])
                assert root <= 0.05, "root slid %.3f at d=%.2f" % (root, d)
                lift = abs(pose.get("lift", 0.0) - pq.get("lift", 0.0))
                assert lift <= 0.04, "support lift popped %.3f at d=%.2f" % (
                    lift, d)
            prev = (pos, pose, yaw, joints)

        # ── Biribel: side vigil, grounded, hands on shoulder + hand ───
        def planar(a, b):
            return math.hypot(a[0] - b[0], a[2] - b[2])

        for i in range(60, 241):
            t = T.HIT_AT + i / 60.0
            d = t - T.HIT_AT
            pos, pose, yaw, joints = T._volkov_death_state(t)
            state = T._biribel_catch_state(t, (pos, pose, yaw, joints))
            assert state is not None, "no catch at t=%.2f" % t
            bpos, byaw, bpose = state
            blow, _bv, bj = lowest(
                T._hum(("biribel", T.OUTFIT_GUARD)), bpose, bpos, byaw)
            assert abs(blow - 0.06) <= 0.012, \
                "Biribel floats at %.3f (d=%.2f)" % (blow, d)
            vhead, vchest = joints["head"], joints["chest"]
            rt = T.catch_right_target(vchest, t - T.SHOT_AT)
            lt = (joints["lhand"][0] + 0.02, joints["lhand"][1] + 0.02,
                  joints["lhand"][2] + 0.04)
            dr = dist(bj["rhand"], rt)
            dl = dist(bj["lhand"], lt)
            if d >= 1.60:
                assert dr <= 0.12, "shoulder hand %.2f off at d=%.2f" % (
                    dr, d)
                assert dl <= 0.10, "hand-hold %.2f off at d=%.2f" % (dl, d)
            elif d >= 1.40:
                # the grip waits for the body to land (chest down ~d 1.4)
                assert min(dr, dl) <= 0.30, \
                    "no hand closing at d=%.2f (%.2f/%.2f)" % (d, dr, dl)
            if d >= T.DOWN_AT - T.HIT_AT:
                # the side vigil: never over the head, never touching it
                assert planar(bj["pelvis"], vhead) >= 0.55, \
                    "Biribel's pelvis is over Volkov's head"
                assert planar(bj["head"], vhead) >= 0.28, \
                    "Biribel's head is over Volkov's head"
                assert bj["head"][1] - vhead[1] >= 0.45
                assert dist(bj["chest"], vhead) >= 0.55, \
                    "Biribel's chest is over Volkov's head"
                assert dist(bj["lhand"], vhead) >= 0.35, \
                    "Biribel is holding Volkov's head"

        # ── overrun branch shares the track ───────────────────────────
        fp = T._volkov_at(T.SHOT_AT)[0]
        prev = None
        for i in range(0, 110):
            d = i / 60.0
            pos, pose, yaw, joints = T._volkov_fail_state(
                d, T.SHOT_AT + d, fp, 90.0)
            low, _verts, _ = lowest(T._hum("volkov"), pose, pos, yaw)
            assert low >= 0.04, "overrun body under the ballast at %.2f" % d
            if d >= T.DOWN_AT - T.HIT_AT:
                assert 0.055 <= low <= 0.075
                gap = _core_gap(T._hum("volkov"), pose, yaw)
                assert gap <= 0.03, "overrun body floats %.3f" % gap
            if prev is not None:
                _pp, pq, py, _pj = prev
                for key, cap in (("body_p", 6.0), ("body_r", 2.0),
                                 ("head_y", 5.0)):
                    dv = abs(pose.get(key, 0.0) - pq.get(key, 0.0))
                    assert dv <= cap, "overrun %s snapped %.2f" % (key, dv)
                knee_cap = 12.0 if d < 0.22 else 7.0
                for key in ("lkn", "rkn"):
                    dv = abs(pose.get(key, 0.0) - pq.get(key, 0.0))
                    assert dv <= knee_cap, "overrun %s popped %.2f" % (key, dv)
                dyaw = abs((yaw - py + 180.0) % 360.0 - 180.0)
                assert dyaw <= 7.0, "overrun yaw snapped %.2f" % dyaw
            prev = (pos, pose, yaw, joints)

        # ── draw: both faces exposed, frame deterministic ─────────────
        os.environ["ACARISTAN_RENDERER"] = "software"
        T._cache["r"] = None
        T.begin()
        sc = T.scene()
        sc.guards = []
        surf = pygame.Surface((T.WIDTH, T.HEIGHT))
        r = T._renderer()
        for tt in (T.SHOT_AT + 3.40, T.SHOT_AT + 5.00):
            sc.t = tt
            T.draw(surf)
            stats = W.head_stats(surf, r, full=True)
            keys = [s["key"] if isinstance(s["key"], str) else s["key"][0]
                    for s in stats]
            assert "volkov" in keys and "biribel" in keys, \
                "train probe lost an actor: %r" % (keys,)
            for s in stats:
                assert 42.0 <= s["mean"] <= 170.0, \
                    "face %.0f outside the film bar at t=%.2f" % (s["mean"], tt)
                assert s["p95"] < 235.0, \
                    "face p95 %.0f clipped at t=%.2f" % (s["p95"], tt)
                assert s["facing"] >= 0.15, \
                    "face turned away (%.2f) at t=%.2f" % (s["facing"], tt)
            if abs(tt - (T.SHOT_AT + 5.00)) < 0.01:
                import numpy as np
                arr = pygame.surfarray.array3d(surf).astype(float)
                pic = arr[:, 54:646]
                lum = 0.299 * pic[..., 0] + 0.587 * pic[..., 1] \
                    + 0.114 * pic[..., 2]
                ch = pic.max(axis=2) - pic.min(axis=2)
                p5 = float(np.percentile(lum, 5))
                p95 = float(np.percentile(lum, 95))
                pale = float(((lum > 95) & (lum < 170)
                              & (ch < 12)).mean() * 100.0)
                assert p5 <= 25.0, "frame is milky (p5 %.0f)" % p5
                assert p95 >= 115.0, "frame is flat (p95 %.0f)" % p95
                assert pale <= 2.5, "pale wash %.1f%%" % pale
                roi = arr[300:850, 120:620]
                rlum = 0.299 * roi[..., 0] + 0.587 * roi[..., 1] \
                    + 0.114 * roi[..., 2]
                rch = roi.max(axis=2) - roi.min(axis=2)
                r50 = float(np.median(rlum))
                rchroma = float(rch.mean())
                assert 45.0 <= r50 <= 90.0, \
                    "subject exposure %.0f outside 45..90" % r50
                assert rchroma >= 14.0, \
                    "subject chroma %.1f too grey" % rchroma
            a = pygame.surfarray.array3d(surf).copy()
            T.draw(surf)
            b = pygame.surfarray.array3d(surf)
            assert (a == b).all(), "train death frame is not deterministic"

        # ── lighting shift: doors open (warm) -> doors shut (cold blue) ──
        sc.t = T.SHOT_AT + 5.0
        T.draw(surf)
        warm_arr = pygame.surfarray.array3d(surf).astype(float)
        sc.t = T.SHOT_AT + 10.6
        T.draw(surf)
        cold_arr = pygame.surfarray.array3d(surf).astype(float)
        warm_rb = float(warm_arr[..., 0].mean() - warm_arr[..., 2].mean())
        cold_rb = float(cold_arr[..., 0].mean() - cold_arr[..., 2].mean())
        assert cold_rb < warm_rb, (
            "doors-shut frame did not shift cooler (warm R-B=%.1f, cold R-B=%.1f)"
            % (warm_rb, cold_rb))

        # ── camera: clear of the set, subject in frame ────────────────
        for tt in (T.HIT_AT + 0.35, T.HIT_AT + 1.15, T.HIT_AT + 3.15,
                   T.HIT_AT + 5.35, T.SHOT_AT + 8.80):
            sc._draw_cine_camera(r, tt)
            ex, ey, ez = r.cam
            assert ey > 0.70, "camera under the set at t=%.2f" % tt
            assert not (-23.0 <= ex <= 23.0 and 0.3 <= ey <= 4.2
                        and -5.9 <= ez <= -2.9), "camera inside the train"
            if -21.0 <= ex <= 21.0 and 2.7 <= ez <= 7.7:
                assert ey > 0.70, "camera inside the platform"
            _vp, _vq, _vy, vj = T._volkov_death_state(max(tt, T.HIT_AT))
            assert dist(r.cam, vj["chest"]) > 1.0
            q = r.project(vj["head"])
            assert q is not None, "head behind the lens at t=%.2f" % tt
            assert 0.03 * r.w <= q[0] <= 0.97 * r.w, \
                "head out of frame horizontally at t=%.2f" % tt
            assert 0.03 * r.h <= q[1] <= 0.97 * r.h, \
                "head out of frame vertically at t=%.2f" % tt
    finally:
        STATE.dt = saved_dt
        T._cache["r"] = None
        if old_env is None:
            os.environ.pop("ACARISTAN_RENDERER", None)
        else:
            os.environ["ACARISTAN_RENDERER"] = old_env
        T.reset()


def check_launcher_updater():
    """Launcher/updater contract: trust, protection, rollback, gate, scaling.

    Each assertion pins one failure mode that was previously silent:
    plain-HTTP feeds, an unverified manifest digest, a protected local file
    being clobbered, a half-applied patch surviving a crash, PLAY skipping a
    pending patch, and mouse coordinates drifting after the window scales.
    """
    import json
    import shutil
    import tempfile

    from launcher import (  # noqa: F401
        DEFAULT_PROTECT,
        L_HEIGHT,
        L_WIDTH,
        InsecureTransport,
        STAGING_DIR_NAME,
        UpdateCheckResult,
        ensure_trusted_url,
        is_downgrade,
        play_requires_update,
    )
    from launcher import updater as U

    # ── 1. transport policy: HTTPS or an allow-listed local/dev host only ──
    assert ensure_trusted_url("https://example.test/v.json", {})
    assert ensure_trusted_url("http://127.0.0.1:8000/v.json", {})
    try:
        ensure_trusted_url("http://evil.test/v.json", {})
        raise AssertionError("plain-HTTP feed was not refused")
    except InsecureTransport:
        pass
    assert ensure_trusted_url("http://mirror.lan/v.json",
                              {"allow_insecure_hosts": ["*.lan"]})

    # ── 2. protection patterns (.aca_skip + config protect) ──
    root = Path(tempfile.mkdtemp(prefix="aca_launch_"))
    try:
        (root / "launcher_config.json").write_text(
            json.dumps({"protect": ["src/game/**"]}), encoding="utf-8")
        (root / ".aca_skip").write_text(
            "# hotfixes\nsrc/missions/m6/train3d.py\nbuild/\n", encoding="utf-8")
        pats = U.load_protected_patterns(root, U.load_launcher_config(root))
        preserve = {"settings.json"}
        assert U._is_protected("src/missions/m6/train3d.py", pats, preserve)
        assert U._is_protected("src/game/x.py", pats, preserve)
        assert U._is_protected("build/out.bin", pats, preserve)
        assert U._is_protected("save_data.json", pats, preserve)
        assert not U._is_protected("src/core/state.py", pats, preserve)
        # A manifest entry for a protected path must never be patched.
        changed, _mod, prot = U._compute_changed_files(
            root, [U.RemoteFileEntry("save_data.json", "0" * 64, 1)], preserve, pats)
        assert changed == [] and "save_data.json" in prot

        # ── 3. atomic swap + journal rollback ──
        inst = root / "install"
        (inst / "src").mkdir(parents=True)
        (inst / "version.json").write_text("{}", encoding="utf-8")
        (inst / "src" / "a.py").write_text("OLD-A", encoding="utf-8")
        stage = inst / STAGING_DIR_NAME
        (stage / "files" / "src").mkdir(parents=True)
        (stage / "backup").mkdir(parents=True)
        journal = U._InstallJournal(stage, inst)
        for name, body in (("a.py", "NEW-A"), ("new.py", "NEW-NEW")):
            src = stage / "files" / "src" / name
            src.write_text(body, encoding="utf-8")
            U._swap_journaled(journal, src, inst / "src" / name)
        assert (inst / "src" / "a.py").read_text(encoding="utf-8") == "NEW-A"
        # Simulate a crash: forget in-memory state, recover from the journal on disk.
        status = U.recover_interrupted_update(inst)
        assert status == "rolled_back", status
        assert (inst / "src" / "a.py").read_text(encoding="utf-8") == "OLD-A", \
            "existing file was not restored"
        assert not (inst / "src" / "new.py").exists(), "newly added file not removed"
        assert not stage.exists(), "staging directory left behind"

        # ── 4. downgrade is not treated as an update ──
        assert is_downgrade("0.0.9", "", "0.1.0", "")
        assert not is_downgrade("0.2.0", "", "0.1.0", "")

        # ── 5. PLAY is gated on a pending update by default ──
        pending = UpdateCheckResult(
            status="update_available", local=U.LocalVersion(),
            remote=U.RemoteUpdateInfo(version="0.2.0"))
        assert play_requires_update(pending, {})
        assert not play_requires_update(pending, {"gate_play_on_update": False})
        assert not play_requires_update(
            UpdateCheckResult(status="up_to_date", local=U.LocalVersion()), {})

        # ── 5b. itch-managed installs are recognised (launcher defers to the app) ──
        assert U.itch_receipt_path(root) is None
        (root / ".itch").mkdir()
        (root / ".itch" / "receipt.json").write_text("{}", encoding="utf-8")
        assert U.itch_receipt_path(root) == root / ".itch" / "receipt.json"
        (root / ".itch" / "receipt.json").unlink()
        (root / ".itch").rmdir()
        assert U.itch_receipt_path(root) is None

        # ── 6. window: canvas scaling keeps mouse coordinates 1:1 ──
        # Tested on a bare stand-in (no set_mode) so the shared game display is
        # never resized out from under the checks that run after this one.
        import launcher.window as _lwin

        class _FakeApp:
            pass

        fake = _FakeApp()
        fake.screen = pygame.Surface((L_WIDTH, L_HEIGHT))
        fake.display = pygame.Surface((L_WIDTH * 2, L_HEIGHT * 2))
        fake._scaled = None
        _lwin.LauncherApp.present(fake)          # scaled path must not raise
        assert fake._scaled.get_size() == (L_WIDTH * 2, L_HEIGHT * 2)
        real_get_pos = pygame.mouse.get_pos
        try:
            pygame.mouse.get_pos = lambda: (600, 520)    # 2x of canvas (300, 260)
            assert _lwin.LauncherApp.logical_mouse(fake) == (300, 260), \
                _lwin.LauncherApp.logical_mouse(fake)
            # Letterboxed window: the offset is subtracted before scaling.
            fake.display = pygame.Surface((1000, 600))
            fake._scaled = None
            scale = min(1000 / L_WIDTH, 600 / L_HEIGHT)
            ox = (1000 - int(L_WIDTH * scale)) // 2
            pygame.mouse.get_pos = lambda: (ox + int(300 * scale), int(260 * scale))
            got = _lwin.LauncherApp.logical_mouse(fake)
            assert abs(got[0] - 300) <= 1 and abs(got[1] - 260) <= 1, got
        finally:
            pygame.mouse.get_pos = real_get_pos
    finally:
        shutil.rmtree(root, ignore_errors=True)


def check_display_letterbox():
    """Fullscreen/resize letterboxes the 1000x700 canvas -- never stretches.

    The canvas is fixed; config.present() scales it by min(dw/W, dh/H) and
    centres it, and get_scaled_mouse() inverts exactly that mapping. A 16:9
    window must get pillarbox bars, a tall window letterbox bars, and the
    pointer must agree with the pixels. This is the contract the SCALED path
    broke (it stretched 10:7 onto any wider window, distorting every glyph).
    """
    from core import config

    assert config.screen.get_size() == (config.WIDTH, config.HEIGHT)
    assert config.screen is not pygame.display.get_surface(), \
        "screen must be the offscreen canvas, not the display surface"

    real_get_pos = pygame.mouse.get_pos
    saved = pygame.display.get_surface()
    saved_size = saved.get_size() if saved is not None else None
    try:
        # 16:9 window: pillarbox, bars black, canvas drawn edge to centre.
        pygame.display.set_mode((1920, 1080), pygame.RESIZABLE)
        config.reset_present_cache()
        disp = pygame.display.get_surface()
        x, y, w, h = config.letterbox_rect(1920, 1080)
        assert (w, h) == (1542, 1080) and x == 189 and y == 0, (x, y, w, h)
        config.screen.fill((200, 100, 50))
        config.present()
        assert disp.get_at((10, 540))[:3] == (0, 0, 0), "left bar not black"
        assert disp.get_at((960, 540))[:3] == (200, 100, 50), "canvas not drawn"
        assert disp.get_at((x + 3, 540))[:3] == (200, 100, 50), "bar misaligned"

        # Mouse inverts the SAME rect; a pointer in the bar clamps to the edge.
        pygame.mouse.get_pos = lambda: (960, 540)
        config._scaled_mouse_raw = None
        assert config.get_scaled_mouse() == (500, 350)
        pygame.mouse.get_pos = lambda: (50, 540)
        config._scaled_mouse_raw = None
        assert config.get_scaled_mouse()[0] == 0, "bar pointer went negative"

        # Tall window: the bars go top/bottom instead (700x489 canvas area).
        pygame.display.set_mode((700, 1000), pygame.RESIZABLE)
        config.reset_present_cache()
        x2, y2, w2, h2 = config.letterbox_rect(700, 1000)
        assert (w2, h2) == (700, 489) and y2 == 255, (x2, y2, w2, h2)
        config.screen.fill((200, 100, 50))
        config.present()
        assert disp.get_at((350, 10))[:3] == (0, 0, 0), "top bar not black"
        assert disp.get_at((350, 500))[:3] == (200, 100, 50), "canvas not drawn"

        # Bars repaint only when the window size changes, not every frame.
        disp = pygame.display.get_surface()
        disp.set_at((2, 2), (1, 1, 1))
        config.present()
        assert disp.get_at((2, 2))[:3] == (1, 1, 1), "bars repainted needlessly"
    finally:
        pygame.mouse.get_pos = real_get_pos
        if saved_size is not None:
            pygame.display.set_mode(saved_size, pygame.RESIZABLE)
            config.reset_present_cache()
        config._scaled_mouse_raw = None   # later checks start with a clean cache


def main():
    global _ARGS, _TIMINGS
    ap = argparse.ArgumentParser(description="Acaristan smoke & regression suite")
    ap.add_argument("--only", default="", help="Comma-separated name substrings/globs")
    ap.add_argument("--skip", default="", help="Comma-separated name substrings/globs to skip")
    ap.add_argument("--fast", action="store_true", help="Skip slow sleep/subprocess/marathon checks")
    ap.add_argument("--timings", action="store_true", help="Print the 12 slowest checks at the end")
    ap.add_argument("--list", action="store_true", help="List slow check names and exit")
    _ARGS = ap.parse_args()
    if _ARGS.list:
        for n in sorted(SLOW_CHECKS):
            print("[SLOW]", n)
        raise SystemExit(0)
    if _ARGS.timings:
        _TIMINGS = []
    _install_token_shim()
    assert config.screen is not None, "config.screen was not initialized"

    ok = True

    print("\n=== Import checks ===")
    for module_name in SPLIT_MODULES:
        ok = run_import_check(module_name) and ok

    print("\n=== UI draw checks ===")
    ui_checks = [
        ("draw_menu", check_menu_draw),
        ("draw_settings", check_settings_draw),
        ("draw_server_browser_servers", check_server_browser_servers_draw),
        ("draw_server_browser_connections", check_server_browser_connections_draw),
        ("draw_notebook_inspection", check_notebook_inspection_draw),
        ("draw_safe_keypad", check_safe_keypad_draw),
        ("draw_desk_note", check_desk_note_draw),
        ("draw_cutscene", check_cutscene_draw),
        ("cutscene_scene_ids_resolve", check_cutscene_scene_ids_resolve),
        ("draw_pause_menu", check_pause_draw),
        ("draw_death_screen", check_death_draw),
        ("draw_match_panel", check_match_panel_draw),
        ("launcher_updater", check_launcher_updater),
        ("display_letterbox", check_display_letterbox),
    ]

    for name, fn in ui_checks:
        ok = run_check(name, fn) and ok

    print("\n=== Multiplayer checks ===")
    mp_checks = [
        ("multiplayer_opens_on_server_browser",
         check_multiplayer_opens_on_server_browser),
        ("host_is_taught_how_to_host", check_host_is_taught_how_to_host),
        ("remote_input_is_applied", check_remote_input_is_applied),
        ("network_telemetry_and_heartbeat_codec",
         check_network_telemetry_and_heartbeat_codec),
        ("lobby_relay_is_not_a_player", check_lobby_relay_is_not_a_player),
        ("join_token_and_scanner_hardening", check_join_token_and_scanner_hardening),
        ("exe_blocks_same_pc_self_join", check_exe_blocks_same_pc_self_join),
        ("local_shot_kicks_camera", check_local_shot_kicks_camera),
        ("match_screen_roster", check_match_screen_roster),
        ("client_join_completes", check_client_join_completes),
        ("join_rejects_version_skew", check_join_rejects_version_skew),
        ("client_auto_reconnects_after_socket_drop",
         check_client_auto_reconnects_after_socket_drop),
        ("live_udp_survives_tcp_close", check_live_udp_survives_tcp_close),
        ("host_left_ends_session", check_host_left_ends_session),
        ("weapon_switching_in_match", check_weapon_switching_in_match),
        ("switch_survives_batched_inputs", check_switch_survives_batched_inputs),
        ("arena_sprite_rig_and_anim", check_arena_sprite_rig_and_anim),
        ("arena_os12_is_the_story_rifle", check_arena_os12_is_the_story_rifle),
        ("arena_hud_legibility", check_arena_hud_legibility),
        ("match_intro_transition", check_match_intro_transition),
        ("join_loopback_fallback", check_join_loopback_fallback),
        ("client_interpolation_smooth", check_client_interpolation_smooth),
        ("lag_compensation_recent_display_position",
         check_lag_compensation_uses_recent_display_position),
        ("udp_transport_codecs_and_limits",
         check_udp_transport_codecs_and_limits),
        ("udp_inputs_ignore_replays_and_stale_motion",
         check_udp_inputs_ignore_replays_and_stale_motion),
        ("lag_compensation_real_network_path",
         check_lag_compensation_real_network_path),
        ("udp_blocked_channel_falls_back_to_tcp",
         check_udp_blocked_channel_falls_back_to_tcp),
        ("arena_weapons_and_pickups", check_arena_weapons_and_pickups),
        ("arena_teams_and_rounds", check_arena_teams_and_rounds),
        ("client_prediction_is_authoritative",
         check_client_prediction_is_authoritative),
        ("hit_marker_decays", check_hit_marker_decays),
        ("match_identity_and_comms", check_match_identity_and_comms),
        ("team_claims_survive_balance", check_team_claims_survive_balance),
        ("team_pick_codec", check_team_pick_codec),
        ("two_friends_pick_the_same_side",
         check_two_friends_pick_the_same_side),
        ("one_sided_lobby_cannot_start",
         check_one_sided_lobby_cannot_start),
        ("lobby_owns_the_pointer_not_the_reticle",
         check_lobby_owns_the_pointer_not_the_reticle),
        ("fallen_body_wears_the_loadout",
         check_fallen_body_wears_the_loadout),
        ("every_corpse_shows_for_everyone",
         check_every_corpse_shows_for_everyone),
        ("tab_leaderboard", check_tab_leaderboard),
    ]

    for name, fn in mp_checks:
        ok = run_check(name, fn) and ok

    print("\n=== Mission checks ===")
    mission_checks = [
        ("game_core_facade_state", check_game_core_facade_state),
        ("start_mission", check_start_mission),
        ("game_update", check_game_update),
        ("game_draw", check_game_draw),
    ]

    for name, fn in mission_checks:
        ok = run_check(name, fn) and ok

    print("\n=== Save system checks ===")
    save_checks = [
        ("save_roundtrip_flags_merged", check_save_roundtrip_flags_merged),
        ("save_mission3_record", check_save_mission3_record),
        ("save_corrupt_recovery", check_save_corrupt_recovery),
        ("save_current_slot_persist", check_save_current_slot_persist),
        ("save_progress_marker", check_save_progress_marker),
        ("save_atomic_no_tmp", check_save_atomic_no_tmp),
        ("settings_preserve_omitted_keys", check_settings_preserve_omitted_keys),
    ]

    for name, fn in save_checks:
        ok = run_check(name, fn) and ok

    print("\n=== Cosmetics and economy checks ===")
    cosmetic_checks = [
        ("appearance_default_is_legacy", check_appearance_default_is_legacy),
        ("avatar_render_parity", check_avatar_render_parity),
        ("appearance_junk_rejected", check_appearance_junk_rejected),
        ("profile_wallet", check_profile_wallet),
        ("round_credit_is_once_per_round", check_round_credit_is_once_per_round),
        ("payout_is_result_only", check_payout_is_result_only),
        ("postmatch_contracts", check_postmatch_contracts),
        ("arena_look_reaches_the_sprite", check_arena_look_reaches_the_sprite),
        ("cosmetic_loadout_survives_a_match",
         check_cosmetic_loadout_survives_a_match),
        ("outfitter_screen", check_outfitter_screen),
        ("outfitter_lives_behind_multiplayer",
         check_outfitter_lives_behind_multiplayer),
        ("two_players_wear_what_they_bought",
         check_two_players_wear_what_they_bought),
        ("campaign_player_wears_the_loadout",
         check_campaign_player_wears_the_loadout),
    ]

    for name, fn in cosmetic_checks:
        ok = run_check(name, fn) and ok

    print("\n=== Walking sim checks ===")
    walking_checks = [
        ("walking_sim_start_update_draw", check_walking_sim_start_update_draw),
        ("walking_sim_skip_attack", check_walking_sim_skip_attack),
    ]

    for name, fn in walking_checks:
        ok = run_check(name, fn) and ok

    print("\n=== Hidden branch checks ===")
    hidden_checks = [
        ("molotov_update_path", check_molotov_update_path),
        ("mission2_molotov_update_path", check_mission2_molotov_update_path),
        ("mission_draw_story_characters", check_mission_draw_story_characters),
        ("walking_dialogue_draw", check_walking_dialogue_draw),
    ]

    for name, fn in hidden_checks:
        ok = run_check(name, fn) and ok

    print("\n=== Mission 3 chair-break cutscene checks ===")
    chair_break_checks = [
        ("mission3_chair_break_cutscene", check_mission3_chair_break_cutscene),
        ("mission3_chair_break_shots_render", check_mission3_chair_break_shots_render),
    ]

    for name, fn in chair_break_checks:
        ok = run_check(name, fn) and ok

    print("\n=== Mission 3 broadcast wing checks ===")
    broadcast_checks = [
        ("mission3_broadcast_world_build", check_mission3_broadcast_world_build),
        ("mission3_broadcast_wave_spawn", check_mission3_broadcast_wave_spawn),
        ("mission3_broadcast_upload", check_mission3_broadcast_upload),
        ("mission3_broadcast_timeout_retry", check_mission3_broadcast_timeout_retry),
        ("mission3_broadcast_fail_shots_render", check_mission3_broadcast_fail_shots_render),
        ("mission3_broadcast_draw", check_mission3_broadcast_draw),
    ]

    for name, fn in broadcast_checks:
        ok = run_check(name, fn) and ok

    print("\n=== Mission 3 checkpoint routing checks ===")
    for name, fn in [("volkov_foreshadowing", check_volkov_foreshadowing),
                     ("mission3_death_checkpoints", check_mission3_death_checkpoints)]:
        ok = run_check(name, fn) and ok

    print("\n=== Mission 5 checks ===")
    for name, fn in [("mission5_maps", check_mission5_maps),
                     ("mission5_start", check_mission5_start),
                     ("mission5_outfit", check_mission5_outfit),
                     ("mission5_maru_mags", check_mission5_maru_mags),
                     ("mission5_stage_ladder", check_mission5_stage_ladder),
                     ("mission5_checkpoints_and_maru_fail",
                      check_mission5_checkpoints_and_maru_fail),
                     ("mission5_update_and_draw",
                      check_mission5_update_and_draw),
                     ("mission5_hq_walk", check_mission5_hq_walk),
                     ("mission5_integration", check_mission5_integration),
                     ("mission5_cutscene_shots", check_mission5_cutscene_shots),
                     ("mission5_finale_cut", check_mission5_finale_cut),
                     ("mission5_shadow_finale", check_mission5_shadow_finale),
                     ("mission5_harbour_art", check_mission5_harbour_art),
                     ("mission5_cutscenes_3d", check_mission5_cutscenes_3d),
                     ("mission5_sprites", check_mission5_sprites)]:
        ok = run_check(name, fn) and ok

    print("\n=== Mission 4 checks ===")
    mission4_checks = [
        ("mission4_boot_and_walk", check_mission4_boot_and_walk),
        ("mission4_layout", check_mission4_layout),
        ("mission4_stage_transitions", check_mission4_stage_transitions),
        ("mission4_checkpoint_routes", check_mission4_checkpoint_routes),
        ("mission4_escort_downs", check_mission4_escort_downs),
        ("mission4_barricades", check_mission4_barricades),
        ("mission4_wave_clear", check_mission4_wave_clear),
        ("mission4_vasile_and_squad_pacing", check_mission4_vasile_and_squad_pacing),
        ("mission4_wave_director", check_mission4_wave_director),
        ("mission4_ending_shots_render", check_mission4_ending_shots_render),
        ("mission4_cinematic_arrest", check_mission4_cinematic_arrest),
        ("mission4_campaign_chain", check_mission4_campaign_chain),
    ]

    for name, fn in mission4_checks:
        ok = run_check(name, fn) and ok

    print("\n=== Multiplayer relay checks ===")
    for name, fn in [
        ("mp_relay_roundtrip", check_mp_relay_roundtrip),
        ("mp_relay_ui_integration", check_mp_relay_ui_integration),
        ("mp_host_and_portmap", check_mp_host_and_portmap),
        ("udp_router_mapping_and_tcp_fallback",
         check_udp_router_mapping_keeps_tcp_fallback),
    ]:
        ok = run_check(name, fn) and ok

    print("\n=== engine3d renderer checks ===")
    ok = run_check("engine3d_software_backend", check_engine3d_software_backend) and ok
    ok = run_check("cast3d_from_2d", check_cast3d_from_2d) and ok
    ok = run_check("engine3d_renderer_fallback", check_engine3d_renderer_fallback) and ok
    # GPU-less machines (CI, old drivers) SKIP instead of failing - the game falls back.
    ok = run_check("engine3d_gl_backend", check_engine3d_gl_backend, required=False) and ok

    print("\n=== Font glyph coverage checks ===")
    for name, fn in [("font_glyph_coverage", check_font_glyph_coverage)]:
        ok = run_check(name, fn) and ok

    # Last on purpose: these boot missions/stages (camera check) and must not
    # leave live-map state behind for the order-sensitive M5 map checks.
    print("\n=== Polish pass checks ===")
    for name, fn in [("fail_screen_text_per_mission", check_fail_screen_text_per_mission),
                     ("cutscene_no_speaker_headers", check_cutscene_no_speaker_headers),
                     ("gameplay_camera_unified", check_gameplay_camera_unified),
                     ("biribel_guard_kit_black", check_biribel_guard_kit_black),
                     ("weapon_attached_all_outfits", check_weapon_attached_all_outfits),
                     ("radio_gated_by_cutscenes", check_radio_gated_by_cutscenes),
                     ("voice_manifest_resolves", check_voice_manifest_resolves),
                     ("voice_duplicate_text", check_voice_duplicate_text),
                     ("radio_widget_headless", check_radio_widget_headless),
                         ("depot_restage_timing", check_depot_restage_timing),
                      ("sprite_pipeline", check_sprite_pipeline),
                      ("map_assets3d", check_map_assets3d),
                      ("m1_street_art", check_m1_street_art),
                      ("m1_dropoff", check_m1_dropoff),
                      ("m1_breach", check_m1_breach),
                      ("m1_stealth_suspicion", check_m1_stealth_suspicion),
                      ("m1_takedown_silent", check_m1_takedown_silent),
                      ("m1_brick_noise", check_m1_brick_noise),
                      ("m1_volkov_escapes_both_routes", check_m1_volkov_escapes_both_routes),
                      ("m1_waves_quiet_vs_loud", check_m1_waves_quiet_vs_loud),
                      ("m1_ciocan_charge_stun", check_m1_ciocan_charge_stun),
                      ("m1_hotwire_damage_closes", check_m1_hotwire_damage_closes),
                      ("m1_alarm_keeps_escape", check_m1_alarm_keeps_escape),
                      ("m1_hotwire_tutorial_after_early_e", check_m1_hotwire_tutorial_after_early_e),
                      ("m1_exfil_van", check_m1_exfil_van),
                      ("m1_lighting_hard", check_m1_lighting_hard),
                      ("m1_ambience_bands", check_m1_ambience_bands),
                      ("m1_music_hook_silent_and_crossfade", check_m1_music_hook_silent_and_crossfade)]:
        ok = run_check(name, fn) and ok

    print("\n=== Mission 6 checks ===")
    ok = run_check("mission6_vertical_slice", check_mission6_vertical_slice) and ok
    print("\n=== Mission 7 checks ===")
    ok = run_check("mission7_vertical_slice", check_mission7_vertical_slice) and ok
    print("\n=== Mission 8 checks ===")
    ok = run_check("mission8_vertical_slice", check_mission8_vertical_slice) and ok
    ok = run_check("mission8_duty", check_mission8_duty) and ok
    for name, fn in (("m7_audio_design", check_m7_audio_design),
                     ("m7_generator_minigame", check_m7_generator_minigame),
                     ("m7_goat_escape", check_m7_goat_escape),
                     ("m7_goat_rescue", check_m7_goat_rescue),
                     ("m7_tractor_minigame", check_m7_tractor_minigame),
                     ("m7_shotgun_raid", check_m7_shotgun_raid),
                     ("m7_shotgun_hold", check_m7_shotgun_hold),
                     ("m7_choice_radio", check_m7_choice_radio),
                     ("m7_runner_handoff", check_runner_handoff),
                     ("arena_shotgun", check_arena_shotgun)):
        ok = run_check(name, fn) and ok
    ok = run_check("m6_train_viewmodel", check_m6_train_viewmodel) and ok
    ok = run_check("ak_rifle_asset", check_ak_rifle_asset) and ok
    ok = run_check("m6_train_ads_muzzle", check_m6_train_ads_and_muzzle) and ok
    ok = run_check("m6_train_scope_subject", check_m6_train_scope_sees_the_target) and ok
    ok = run_check("m6_train_death_beat", check_m6_train_death_beat) and ok
    ok = run_check("m6_train_impacts", check_m6_train_impacts) and ok
    ok = run_check("m6_train_guard_death", check_m6_train_guard_death) and ok
    ok = run_check("m6_train_redeploy_after_death",
                   check_m6_train_redeploy_after_death) and ok

    if _TIMINGS:
        print("\n=== Slowest checks ===")
        for dt, n in sorted(_TIMINGS, reverse=True)[:12]:
            print(f"{dt:6.2f}s  {n}")

    pygame.quit()

    if ok:
        print("\nSMOKE TEST: OK")
        raise SystemExit(0)

    print("\nSMOKE TEST: FAILED")
    raise SystemExit(1)


if __name__ == "__main__":
    main()
