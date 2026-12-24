"""The in-game arena match: entry panel plus the live match runtime.

Extracted from tools/mp_match.py so the menu and the CLI tool can drive the
same code. Two implementations of a netcode host is how you end up
debugging a bug that only happens in the game, or only in the tool, but
never in both.

Why it needs its own socket
---------------------------
The game already holds a *relay client* connection for chat and the server
list, and that connection is outbound. Hosting a match means LISTENING, and
one socket cannot do both. So a match opens its own connection, exactly as
the standalone tool does. The relay keeps running alongside it, so lobby
chat still works during a match -- but it is a DIFFERENT channel to
different people.

That distinction is load-bearing and used to be papered over. The lobby
relay reaches everybody connected to the master, which in practice means
"people who are not in your match". So the match carries its own chat
(``mchat``, relayed by the host over the match socket) on purpose: talking
to the four people you are actually fighting is a different act from talking
in a channel, and one of them is a game mechanic.

Modes
-----
``panel``   map picker + HOST / JOIN, no socket open yet
``hosting`` listening, simulating, broadcasting
``playing`` connected to somebody else's match
Esc always steps back out; it never quits the game.
"""

import hashlib
import hmac
import ipaddress
import math
import os
from engine.core import LEGACY_RNG as _rng_legacy  # RPE6 R6: named 'legacy' rng stream
import secrets
import select
import socket
import sys
import threading
import time
from collections import deque
from pathlib import Path as _Path

import pygame

from core.config import WIDTH, HEIGHT, get_scaled_mouse
from core import profile_store
from core import settings_store
from net import protocol as P
from net import discovery as _disc
from net import roomcode
from net import playit_agent
from net import portmap
from net import rudp as RUDP
from net import tcp_tunnel
from net import udp_punch
from net import udp_relay
from net import udp_transport as UDP
from net.match import Fanout, MatchSession, TICK_RATE
from net.telemetry import NetworkTelemetry
from missions import arena as AR
from missions import defusal as DF
from ui.arena_view3d import make_view
from ui.widgets import clipboard_text
from ui import multiplayer_style as _mp_style
from ui import defusal_ui as _dfui
from ui import mp_postmatch as _postmatch
from engine.core import now_ms as _now_ms  # RPE6 B-001 timebase
from engine.text import T as _T  # RPE6 Phase 4 text table


def _mp_local_build():
    """(version, build) of this running game, announced in the join packet.

    Cached after the first read (version.json does not change mid-session).
    Falls back to the engine version in a bare checkout, and to ("", "") if
    even that is unavailable -- an empty version is simply not announced, and
    an unannounced version is never treated as a mismatch (see the host gate
    in _promote_pending_peer).
    """
    global _MP_LOCAL_BUILD
    if _MP_LOCAL_BUILD is not None:
        return _MP_LOCAL_BUILD
    version, build = "", ""
    try:
        from launcher import load_local_version
        lv = load_local_version(_Path(__file__).resolve().parents[2])
        version, build = str(lv.version), str(lv.build)
    except Exception:
        pass
    if not version:
        try:
            import engine
            version = getattr(engine, "__version__", "") or ""
        except Exception:
            version = ""
    _MP_LOCAL_BUILD = (version, build)
    return _MP_LOCAL_BUILD


_MP_LOCAL_BUILD = None

_MACHINE_TAG = None


def _allow_self_join():
    """Only source runs may host+join on the same PC (never shipped EXEs)."""
    return not getattr(sys, "frozen", False)


def _machine_tag():
    """Stable anonymized tag for this PC so frozen hosts reject self-joins."""
    global _MACHINE_TAG
    if _MACHINE_TAG is not None:
        return _MACHINE_TAG
    raw_id = ""
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"SOFTWARE\Microsoft\Cryptography",
            ) as key:
                val, _ = winreg.QueryValueEx(key, "MachineGuid")
                if isinstance(val, str) and val.strip():
                    raw_id = "w:" + val.strip()
        except OSError:
            pass
    if not raw_id:
        try:
            for p in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
                if os.path.isfile(p):
                    txt = open(p, "r", encoding="utf-8").read().strip()
                    if txt:
                        raw_id = "l:" + txt
                        break
        except OSError:
            pass
    if not raw_id:
        import uuid
        raw_id = "n:%s:%s" % (uuid.getnode(), socket.gethostname())
    _MACHINE_TAG = hashlib.sha256(
        ("aca-mp-host-v1:" + raw_id).encode("utf-8", "replace")
    ).hexdigest()[:16].upper()
    return _MACHINE_TAG


def _local_host_ips():
    ips = {"127.0.0.1", "::1"}
    try:
        lip = portmap.local_ip()
        if lip:
            ips.add(lip)
    except Exception:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None):
            addr = info[4][0]
            if addr:
                ips.add(addr)
    except Exception:
        pass
    return ips


def _is_own_host_target(host):
    h = (host or "").strip().strip("[]").lower()
    if h in ("localhost", "localhost.localdomain", "0.0.0.0", "::", "::1", "127.0.0.1"):
        return True
    try:
        ip = ipaddress.ip_address(h)
    except ValueError:
        return False
    return ip.is_loopback or ip.is_unspecified or str(ip) in _local_host_ips()

STEP = 1.0 / TICK_RATE
SCORE_LIMIT = 15
MAX_PLAYERS = 8
# Movement, in px per 60 Hz tick. These MUST match the host's ArenaSim
# defaults, because the client's predictor runs the identical maths against
# the same walls -- if the two ever disagree, every correction snaps.
PLAYER_SPEED = 5.0
SPRINT_SPEED = 8.2
# How long a kill-feed row stays up.
KILLFEED_FRAMES = 300
# Weapon select keys. Q cycles, 1-3 pick directly. A switch is a REQUEST; the
# host owns the loadout, so a client cannot equip something it has not picked
# up off the map.
WEAPON_KEYS = {
    pygame.K_1: P.WPN_PISTOL,
    pygame.K_2: P.WPN_OS12,
    pygame.K_3: P.WPN_K9,
    pygame.K_4: P.WPN_SHOTGUN,
}
# Q, and the mouse wheel, step to the NEXT weapon carried. Numbers pick one
# outright; cycling is what you actually use mid-fight, because it never
# needs you to remember whether the OS-12 is on 2 or 3. Both go through
# the host, which owns the loadout.
WEAPON_CYCLE_KEYS = (pygame.K_q,)
# The arena match deliberately does NOT use the lobby's port (27015, where
# the relay master lives). Sharing it meant the game's own lobby relay -
# which retries 127.0.0.1:27015 every few seconds - connected straight into
# the match listener the moment a player hosted, was accepted as a player,
# and started a round against a "bot" that never moved. The room code
# carries whichever port we land on, so nobody has to know this number.
DEFAULT_PORT = 27017
# How long an accepted connection may stay silent before it is treated as a
# stray socket rather than a slow player. A real client sends its join
# handshake the instant connect() returns, so this only ever catches things
# that were never going to join.
# An unauthenticated socket is held only briefly and NEVER counts against the
# player slots: a real client sends its handshake the moment connect()
# returns, so anything silent for this long is a scanner.
PENDING_PEER_TIMEOUT = 2.0
# Hard cap on simultaneous unverified sockets (oldest is evicted first), so a
# scan flood cannot exhaust file descriptors either.
MAX_PENDING_PEERS = 8
ACCEPTS_PER_FRAME = 4
JOIN_TOKEN_BYTES = 4  # token_hex -> 8 chars

# How long a CLIENT may hear nothing at all before it decides the host is
# gone. The host owns the match, so silence is fatal: without this a host
# that lost power (rather than closing cleanly) leaves every client in a
# frozen arena forever, because a dead TCP peer that never sends RST simply
# looks like an idle one. Long enough to ride out a hitch or an alt-tab.
HOST_SILENCE_TIMEOUT = 8.0
# After TCP closes, ignore UDP this fresh: it may predate the close.
UDP_CLOSE_DRAIN_SECONDS = 0.25

# Host network choice on the entry panel.
NET_UDP = "udp"
NET_LAN = "lan"
NET_PLAYIT = "playit"
# A Terraria "Hello" frame: the free playit TCP tunnel type we use forwards a
# connection only once it sees one. Newline-ended so it parses as junk.
PLAYIT_PREAMBLE = b"\x0f\x00\x01\x0bTerraria279\n"
NET_MODES = ((NET_UDP, "UDP ONLINE"), (NET_LAN, "LAN ONLY"),
             (NET_PLAYIT, "PLAYIT.GG"))
ANDROID_NET_MODES = ((NET_UDP, "UDP ONLINE"), (NET_LAN, "LAN ONLY"),
                     (NET_PLAYIT, "PLAYIT (EXT)"))
# One-line trade-off under the host choice: (text, good?).
NET_NOTES = {
    NET_UDP: ("DIRECT P2P - LOWEST LATENCY (AUTO-RELAY FALLBACK)", True),
    NET_LAN: ("LOCAL NETWORK - DIRECT UDP (SAME ROUTER)", True),
    NET_PLAYIT: ("PLAYIT.GG TUNNEL - DEDICATED EXTERNAL ENDPOINT", False),
}
ANDROID_NET_NOTES = {
    NET_UDP: ("DIRECT P2P / UPnP (WAN RELAYS ARE PC-ONLY)", True),
    NET_LAN: ("LOCAL WI-FI / HOTSPOT - DIRECT UDP", True),
    NET_PLAYIT: ("EXTERNAL PC PLAYIT ADDRESS ONLY (NO ANDROID DAEMON)", False),
}
# The HOW TO overlay: numbered steps per host choice (\n wraps), then joining.
NET_GUIDES = {
    NET_UDP: ("UDP ONLINE", (
        "Press LAUNCH OPERATION. KRAPNET checks UPnP and verifies your port\n"
        "from outside; if blocked, it opens a free relay and punches P2P UDP.",
        "Green link: direct P2P UDP established for lowest latency.",
        "Amber link: strict NAT/Double NAT detected; traffic starts on relay\n"
        "and upgrades to direct UDP on join. Pick PLAYIT.GG for dedicated relay.",
        "Share the full ROOMCODE@TOKEN invite with your squad.")),
    NET_LAN: ("LAN ONLY", (
        "Connect on the same local network, Wi-Fi, or virtual LAN (Hamachi,\n"
        "Radmin, Tailscale, ZeroTier).",
        "Press LAUNCH OPERATION. Your room also broadcasts automatically to LAN.",
        "Friends cannot connect? Allow the game in Windows Firewall.")),
    NET_PLAYIT: ("PLAYIT.GG", (
        "Leave the address empty and press LAUNCH OPERATION.",
        "Your browser opens playit.gg: sign in or make a free account,\n"
        "then approve the game.",
        "The game makes a TCP and a UDP tunnel and hosts. Next time the\n"
        "saved address hosts at once.",
        "Asked to add tunnels? Add a Terraria tunnel and a UDP tunnel to\n"
        "127.0.0.1:27017, then paste both as TCP+UDP in the field.")),
}
ANDROID_NET_GUIDES = {
    NET_UDP: ("UDP ONLINE (ANDROID)", (
        "Press LAUNCH OPERATION. KRAPNET checks router UPnP and direct\n"
        "P2P reachability. bore, Pinggy SSH, and ngrok are desktop-only.",
        "On mobile data (CGNAT) or blocked Wi-Fi, use LAN ONLY on the\n"
        "same Wi-Fi/hotspot or have a PC host open a relay room.",
        "Share the full ROOMCODE@TOKEN invite with your squad.")),
    NET_LAN: ("LAN ONLY (ANDROID)", (
        "Connect phones and PCs to the same Wi-Fi router, phone hotspot,\n"
        "or mesh VPN (Tailscale, ZeroTier).",
        "Press LAUNCH OPERATION. Your lobby broadcasts on LAN automatically.",
        "Public guest Wi-Fi with client isolation blocks peer discovery.")),
    NET_PLAYIT: ("PLAYIT.GG (EXTERNAL)", (
        "The playit.gg daemon (playitd.exe) is desktop-only and cannot\n"
        "run directly on Android.",
        "To use playit.gg from Android, run playit on a PC/router pointing\n"
        "to this device's LAN IP and paste the TCP+UDP address here.",
        "For phone-to-phone matches, use LAN ONLY or a phone hotspot.")),
}
JOIN_GUIDE = (
    "Paste the whole code, including @TOKEN, and press JOIN MATCH.",
    "Joining needs nothing installed, whatever the host picked.")
# During a temporary TCP failure the client keeps trying the same invite for
# a short window. Rejoining is a fresh seat today, so round stats may reset.
RECONNECT_WINDOW_SECONDS = 20.0
RECONNECT_RETRY_SECONDS = 1.0
RECONNECT_RESERVATION_SECONDS = 35.0
# A peer that has not sent even a heartbeat/input for this long is assumed
# disconnected; freeing the stale socket lets a reconnect claim a slot.
PEER_SILENCE_TIMEOUT = 16.0
# What a host sees where the room code will appear, while the address is
# still being settled. Showing the half-minted code here meant hosts read a
# code out loud that was about to be replaced by a better one.
ROOM_CODE_PENDING_TEXT = "(establishing connection...)"
# Cap on pasted/typed invite codes (must fit Pinggy host:port@TOKEN and
# playit.gg TCP+UDP@TOKEN addresses without truncating @TOKEN).
ADDR_MAX_CHARS = 128

# How long a refused weapon-switch note stays on screen.
TOAST_SECONDS = 1.8

# ── Identity ────────────────────────────────────────────────────────────
# The name is typed on the entry panel and sent in the join handshake, so a
# peer is never seated with a name it has to acquire later. Length is the
# protocol's business (net/protocol.MAX_NAME_CHARS); this is only the field's
# own cap, kept in step with it so the box cannot be filled with text that
# would be silently cut on the wire.
NAME_CHARS = P.MAX_NAME_CHARS
# Shown in an empty name box. Rotates on the same slow clock as the address
# sample so the panel never looks frozen.
NAME_SAMPLES = ("KARPIN", "MAG-7", "VOLKOV", "R12", "MARU")

# ── In-match chat ───────────────────────────────────────────────────────
# Every one of these is about not getting in the way of a fight. The
# composer swallows input wholesale while it is open, so chat is opened
# deliberately with Enter and closed the same way, never by accident mid-run.
CHAT_MAX_INPUT = P.MAX_CHAT_CHARS
CHAT_LINE_H = 16
# Lines shown with the composer open. Enough to follow a conversation without
# covering the player standing next to you.
CHAT_VISIBLE = 6
# How long a message stays legible with the composer CLOSED, in frames. You
# can be shot on the way to the reply, so messages cannot vanish the instant
# you are done typing.
CHAT_IDLE_FRAMES = 260
CHAT_IDLE_VISIBLE = 3
CHAT_MAX_MESSAGES = 40
# Floor on the gap between two lines from one player, in seconds. The host
# enforces this on the relay path so one client cannot flood every other
# player's screen; it is generous enough that a human cannot hit it.
CHAT_MIN_GAP = 0.5

# The drop into a live match. The arena stays frozen for 3 / 2 / 1 / GO;
# the host announces the remaining time so every client shows the same beat
# and waits for the host's explicit "playing" phase before accepting input.
INTRO_SECONDS = 3.2
INTRO_STEP = INTRO_SECONDS / 4.0
ROOM_STATE_INTERVAL = 0.15
PLAY_ROOM_STATE_INTERVAL = 0.35

# Presentation geometry: fits the logical 1000x700 canvas with safe gutters.
PANEL_W, PANEL_H = 940, 644
PAD = 24
GAP_LABEL, GAP_ROW, GAP_BLOCK = 10, 8, 18
CHIP_H, FIELD_H, CTA_H, BACK_H = 36, 42, 44, 32
PANEL_X = (WIDTH - PANEL_W) // 2
PANEL_Y = (HEIGHT - PANEL_H) // 2

# Palette lifted from ui/mp.py's server browser so this screen does not
# look like a different program bolted onto the same game.
C_PANEL_BG = (12, 12, 14)
# Side colours for the lobby board. Warm/cool rather than the factions' own
# uniform greens and blues, because on a dark panel both of those read as
# "rectangle" and the whole point of the board is telling two groups apart at a
# glance from across the room.
TEAM_TINTS = {AR.TEAM_IPA: (214, 132, 62), AR.TEAM_KRAP: (104, 164, 228)}


def _fit_to_font(font, text, max_w):
    """Ellipsize *text* to *max_w* pixels for an already-built font.

    Measured rather than counted: this face is monospace at roughly 9.6px a
    character at size 16, so a fixed character budget overruns the button it was
    written for. Kept local and simple because only status labels need it here.
    """
    text = str(text)
    if font.size(text)[0] <= max_w:
        return text
    while text and font.size(text + "...")[0] > max_w:
        text = text[:-1]
    return (text.rstrip() + "...") if text else ""
C_PANEL_EDGE = (58, 48, 36)
C_ROW_BG = (10, 10, 11)
C_ROW_HOVER = (34, 28, 20)
C_ACCENT = (232, 166, 82)          # the game's orange
C_CYAN = (131, 191, 200)          # selection / focus
C_TEXT = (225, 229, 216)
C_DIM = (148, 162, 157)
C_BAD = (255, 96, 96)

# The three-step explanation on the entry panel. Hosting is the one action in
# this screen that is not self-evident: pressing HOST MATCH does not connect
# you to anyone, it makes YOU the thing other people connect to, and the thing
# they need (a room code) only appears afterwards. Without these lines the
# button reads like "start playing now" and the player waits alone forever.
#
# Stored as (number, action, note) so the panel can give each part its own
# weight and align the note column on the widest action. HOST_HELP is the
# flat, test-readable form of the same data, so the two can never disagree.
HOST_STEPS = (
    ("1", "PRESS HOST MATCH", "the code appears once the address settles"),
    ("2", "SEND THE CODE", "copy it to your friends (Discord, chat...)"),
    ("3", "THEY PASTE IT", "MULTIPLAYER > ARENA MATCH > JOIN MATCH"),
)
HOST_HELP = tuple("%s  %-18s %s" % step for step in HOST_STEPS)


class Wire(object):
    """Bounded nonblocking newline-JSON output queue for the control socket.

    TCP remains the reliable path for lobby/control messages and the fallback
    gameplay route. Partial writes are retained correctly; a blocked socket
    must not lose or truncate the remainder of a JSON line.
    """

    MAX_QUEUED_BYTES = 256 * 1024
    RULES_KEY = "ms-rules"
    # Keep the kernel's share of the backlog bounded without choking TCP's
    # bandwidth-delay product on 300-450 ms relayed routes (8 KB capped
    # throughput to ~15 KB/s and stalled pongs/events behind partial writes).
    KERNEL_SNDBUF = 32 * 1024
    # Nominal gaps between latest-state messages. When the measured round
    # trip climbs above its baseline the link is queueing (a slow relay
    # holds the backlog where nothing can drop it), so these stretch by
    # ``slow`` until the link drains faster than we fill it.
    PACE_GAP = {P.T_SNAPSHOT: 1.0 / 20, P.T_MATCH_STATE: 0.35,
                RULES_KEY: 0.5, P.T_INPUT: 1.0 / 30}
    # Unpaced floor. The host keeps the newest input per tick, so 30 Hz of
    # held state is plenty over TCP and halves the upstream a relay carries.
    MIN_GAP = {P.T_INPUT: 1.0 / 30}
    # Keep paced input interval (4/30 = 133 ms) well below INPUT_STALE_SECONDS.
    MAX_SLOW = 4
    BACKLOG_MS = 250.0
    CALM_MS = 120.0
    # Latency-sensitive control/event frames jump ahead of unstarted bulk state.
    PRIORITY_TYPES = frozenset((
        P.T_PING, P.T_PONG, P.T_EVENTS, P.T_ACTION,
        P.T_UDP_CAND, P.T_UDP_FALLBACK, P.T_KICK, P.T_HOST_LEFT,
    ))

    def __init__(self, sock):
        self.sock = sock
        self.out = deque()       # [bytes, offset, coalesce key or None]
        self.queued_bytes = 0
        self.lock = threading.Lock()
        self.slow = 1
        self._buttons_sent = None
        self._held = {}          # key -> newest data waiting for its gap
        self._next_ok = {}
        self._mins = deque()     # [second, lowest rtt seen in it]
        self._hold_until = 0.0
        self._over_since = None
        self._calm_since = None
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF,
                            self.KERNEL_SNDBUF)
        except (OSError, AttributeError):
            pass

    def _coalesce_key(self, obj):
        """Messages where only the newest copy matters, else None."""
        if not isinstance(obj, dict):
            return None
        kind = obj.get("t")
        if kind == P.T_SNAPSHOT:
            return kind
        if kind == P.T_MATCH_STATE:
            # The sim's partial rules packet must never replace a pending
            # full room state, which may carry a phase change.
            return kind if "session_phase" in obj else self.RULES_KEY
        if kind == P.T_INPUT:
            # Movement is latest-state, but a weapon request is a one-shot
            # and a button change is an edge: a quick click must not be
            # replaced by the release that follows it.
            if ("w" not in obj and "c" not in obj
                    and "dr" not in obj and "pu" not in obj
                    and "th" not in obj and "me" not in obj
                    and obj.get("b") == self._buttons_sent):
                return kind
        return None

    def pace_sample(self, rtt_ms, now=None):
        """Feed one round-trip measurement; adjusts ``slow``."""
        now = time.monotonic() if now is None else now
        with self.lock:
            # Baseline = lowest round trip of the last ~10 s, so it follows a
            # route that really changed and forgets a lucky early sample.
            second = int(now)
            if self._mins and self._mins[-1][0] == second:
                self._mins[-1][1] = min(self._mins[-1][1], rtt_ms)
            else:
                self._mins.append([second, rtt_ms])
            while self._mins[0][0] < second - 10:
                self._mins.popleft()
            # Cap the baseline: steady intercontinental relays can sit near
            # 350-420 ms empty; anything past 450 ms is treated as backlog.
            excess = rtt_ms - min(450.0, min(m[1] for m in self._mins))
            if excess > self.BACKLOG_MS:
                self._calm_since = None
                if self._over_since is None:
                    self._over_since = now
                # A lone retransmit stall is not a backlog; a backlog stays.
                if (now - self._over_since >= 0.5 and now >= self._hold_until
                        and self.slow < self.MAX_SLOW):
                    self.slow *= 2
                    # The slower rate needs about a round trip to show up
                    # in the measurements; doubling sooner overshoots.
                    self._hold_until = now + max(1.0, rtt_ms / 1000.0)
            elif excess < self.CALM_MS:
                self._over_since = None
                if self._calm_since is None:
                    self._calm_since = now
                elif (self.slow > 1 and now - self._calm_since >= 2.0
                        and now >= self._hold_until):
                    self.slow //= 2
                    self._calm_since = now
            else:
                self._over_since = None
                self._calm_since = None

    def _enqueue_locked(self, data, key, priority=False):
        # A newer state replaces every unsent older copy instead of queueing
        # behind it.
        if key is not None and self.out:
            kept = deque()
            for item in self.out:
                if item[2] == key and item[1] == 0:
                    self.queued_bytes -= len(item[0])
                else:
                    kept.append(item)
            self.out = kept
        if self.queued_bytes + len(data) > self.MAX_QUEUED_BYTES:
            # Never evict reliable control/chat. If the queue is full,
            # reject the new item and let the transport watchdog recover.
            return False
        entry = [data, 0, key]
        if priority and self.out:
            # Jump ahead of unstarted coalescible snapshots/match_state while
            # preserving partial writes (offset > 0) and FIFO control order.
            insert_at = len(self.out)
            for i, item in enumerate(self.out):
                if item[1] == 0 and item[2] is not None:
                    insert_at = i
                    break
            self.out.insert(insert_at, entry)
        else:
            self.out.append(entry)
        self.queued_bytes += len(data)
        return True

    def _send(self, obj):
        try:
            data = P.encode(obj)
        except (TypeError, ValueError, OverflowError):
            return False
        with self.lock:
            key = self._coalesce_key(obj)
            priority = isinstance(obj, dict) and obj.get("t") in self.PRIORITY_TYPES
            if isinstance(obj, dict) and obj.get("t") == P.T_INPUT:
                self._buttons_sent = obj.get("b")
                if key is None:
                    # This edge goes now and supersedes any held movement.
                    self._held.pop(P.T_INPUT, None)
            gap = self._gap(key)
            if gap:
                now = time.monotonic()
                if now < self._next_ok.get(key, 0.0):
                    self._held[key] = data
                    return True
                self._held.pop(key, None)
                self._next_ok[key] = now + gap
            return self._enqueue_locked(data, key, priority=priority)

    def _gap(self, key):
        if key is None:
            return 0.0
        if self.slow > 1:
            return self.PACE_GAP[key] * self.slow
        return self.MIN_GAP.get(key, 0.0)

    def flush(self):
        """Write as much as the nonblocking socket will accept."""
        with self.lock:
            if self._held:
                now = time.monotonic()
                for key in list(self._held):
                    if now >= self._next_ok.get(key, 0.0):
                        self._next_ok[key] = now + self._gap(key)
                        self._enqueue_locked(self._held.pop(key), key)
            while self.out:
                data, offset, kind = self.out[0]
                try:
                    sent = self.sock.send(data[offset:])
                except (BlockingIOError, InterruptedError):
                    return False
                except OSError:
                    self.out.clear()
                    self.queued_bytes = 0
                    return False
                if sent <= 0:
                    return False
                self.queued_bytes -= sent
                offset += sent
                if offset == len(data):
                    self.out.popleft()
                else:
                    self.out[0][1] = offset
                    return False
        return True


def _linger_close(sock, timeout=2.0):
    """Drain a half-closed socket until the far end closes, then close it."""
    deadline = time.monotonic() + timeout
    try:
        sock.settimeout(0.2)
        while time.monotonic() < deadline:
            try:
                if not sock.recv(65536):
                    break
            except socket.timeout:
                continue
    except OSError:
        pass
    try:
        sock.close()
    except OSError:
        pass


class Peer(object):
    """One connected client and the player slot it owns.

    Keeping the read buffer and the assigned id together on the connection
    is what stops the classic roster bug: assigning a player id at accept
    time but freeing it somewhere else, so a late joiner inherits a slot
    whose previous owner is still sending input.

    ``player_id`` is None until the connection proves it is a match client
    by sending a join handshake. An accepted socket is not yet a player:
    anything that can reach the port (a lobby relay, a browser, a port
    scan) must not be able to spawn an opponent or start the round.
    """

    def __init__(self, sock, addr, player_id=None):
        self.sock = sock
        self.addr = addr
        self.player_id = player_id
        # The name from the join handshake, or None until it arrives. Held on
        # the connection rather than looked up in the sim because the chat
        # relay has to attribute a line to a sender, and the sender is the
        # socket, not a player id.
        self.name = None
        self.resume_token = ""
        self.wire = Wire(sock) if sock is not None else None
        self.udp_only = (sock is None)
        self.buf = b""
        self.created = time.monotonic()
        self.last_seen = self.created
        self.deferred = None
        self.last_ping_at = 0.0
        self.udp_sock = None
        self.udp_token = ""
        self.udp_addr = None
        self.udp_ready = False
        self.udp_last_seen = 0.0
        self.udp_last_input = 0.0
        self.udp_input_budget = UDP.INPUT_BURST
        self.udp_nonce = None
        self.udp_retry_after = 0.0
        self.udp_last_probe = 0.0
        self.udp_candidates = []
        self.udp_punch_until = 0.0
        self.udp_next_punch = 0.0
        self.udp_cands_sent = ()
        self.udp_last_ping_at = 0.0
        self.rudp = None
        self.rudp_inbox = deque(maxlen=128)
        self._rudp_lock = threading.Lock()

    @property
    def verified(self):
        return self.player_id is not None

    def send_reliable(self, obj):
        """Send *obj* over direct Reliable UDP when ready, else TCP wire."""
        if (self.udp_ready and self.rudp is not None
                and self.udp_sock is not None and self.udp_addr is not None):
            if self.rudp.send(obj, self.udp_sock, self.udp_addr):
                return True
        if self.wire is not None:
            ok = self.wire._send(obj)
            self.wire.flush()
            return ok
        return False

    def close_tcp(self):
        """Close only the bootstrap TCP socket (used when staying on pure UDP)."""
        sock, self.sock = self.sock, None
        self.wire = None
        self.udp_only = True
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass

    def close(self):
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None


def aim_degrees(mouse, player_xy, cam_x, cam_y):
    """Angle from the player toward the mouse, in degrees.

    The mouse is screen-space, so it is converted back to world space
    first. Getting this wrong makes everyone shoot in a direction that
    looks right on their own screen and is nonsense to everybody else.
    """
    wx, wy = mouse[0] + cam_x, mouse[1] + cam_y
    return math.degrees(math.atan2(wy - player_xy[1],
                                   wx - player_xy[0])) % 360.0


def local_axes(keys):
    """WASD / arrows -> (-1..1, -1..1)."""
    dx = dy = 0
    if keys[pygame.K_w] or keys[pygame.K_UP]:
        dy -= 1
    if keys[pygame.K_s] or keys[pygame.K_DOWN]:
        dy += 1
    if keys[pygame.K_a] or keys[pygame.K_LEFT]:
        dx -= 1
    if keys[pygame.K_d] or keys[pygame.K_RIGHT]:
        dx += 1
    return dx, dy


# Callsigns minted for a player who has not typed one of their own. Real
# handles rather than "Player 1", because a stranger reading "P1" over your
# head learns exactly nothing, and learning who is on the other end of the
# gun is the entire point of the name. Built from the same in-universe
# register as the room-code prefixes so it does not look bolted on.
CALLSIGN_STEMS = ("KARPOV", "VOLKOV", "MARU", "SEVA", "OTTO", "LUDMILA",
                  "GRIG", "ZARA", "MIRA", "BORIS", "ANNIKA", "RASK")
CALLSIGN_DIGITS = 100          # lowest two-digit suffix


def mint_callsign():
    """A fresh callsign for a player who has not chosen one."""
    return "%s-%d" % (_rng_legacy.choice(CALLSIGN_STEMS),
                      _rng_legacy.randint(CALLSIGN_DIGITS, 999))


def parse_addr(text):
    """'host', 'host:port', or a pasted cloudflared/ngrok address."""
    t = (text or "").strip().strip('"').strip("'")
    for pre in ("tcp://", "udp://", "http://", "https://"):
        if t.lower().startswith(pre):
            t = t[len(pre):]
    t = t.rstrip("/")
    for sep in ("?", "#", "/"):
        if sep in t:
            t = t.split(sep, 1)[0]
    port = DEFAULT_PORT
    if t.count(":") == 1:
        h, _, p = t.partition(":")
        if p.isdigit() and 1 <= int(p) <= 65535:
            t, port = h, int(p)
    return t or "127.0.0.1", port


class MatchScreen(object):
    """Owns the match-entry panel and, once entered, the match itself.

    One instance lives for the lifetime of the process; ``open_panel``
    raises it from the server browser and ``close`` lowers it. Keeping it
    alive across sessions is what lets a player change map or rejoin
    without the whole thing being rebuilt.
    """

    # Font cache shared by all instances: {(size, bold, mono): pygame Font}.
    # Building a Font is expensive and this panel redraws every frame, so
    # a per-instance cache would still thrash on every screen transition.
    _fonts = {}
    NET_MODES = NET_MODES
    NET_PLAYIT = NET_PLAYIT
    NET_NOTES = NET_NOTES
    NET_GUIDES = NET_GUIDES
    JOIN_GUIDE = JOIN_GUIDE

    def __init__(self):
        # "closed", NOT "panel". The multiplayer screen is the SERVER BROWSER;
        # the arena panel is raised on top of it by ``open_panel`` when the
        # player clicks ARENA MATCH. Starting at "panel" meant every gate in
        # app.py's _MultiplayerState (handle_event / update / render all test
        # ``mode in ("panel", "hosting", "playing")``) treated the panel as
        # live from the first frame, so clicking MULTIPLAYER drew the host/join
        # panel and the server list could never be reached.
        self.mode = "closed"
        self.map_name = "yard"
        # FFA or TDM. Picked on the entry panel, authoritative on the host,
        # and echoed to clients in the match-state packet.
        self.mode_name = AR.MODE_TDM
        self.players = 4
        # How a new room is reached: NET_UDP looks for an internet route
        # (Hamachi, router mapping, then a TCP tunnel as last resort);
        # NET_LAN shares the local address only and probes nothing.
        # NET_PLAYIT shares the host's own playit.gg TCP+UDP tunnel address.
        self.net_mode = NET_UDP
        self.address = ""
        self.playit_address = settings_store.playit_address()
        self._playit_setup = False
        # The name this player competes under. Typed on the entry panel and
        # remembered between sessions, because being asked to retype your
        # handle every time you want to play with strangers is how a name
        # system quietly stops existing.
        self.player_name = settings_store.player_name()
        self.status = ""
        self.srv = None
        self.udp_srv = None
        self.peers = []
        self._udp_peers_by_token = {}
        self._udp_lock = threading.Lock()
        # resume-token -> {player_id, expires_at}; ArenaSim holds the saved
        # player state while a brief connection failure is being repaired.
        self._reconnect_reservations = {}
        # Accepted-but-unverified connections. They become peers only when a
        # join handshake arrives (see _promote_pending_peer).
        self._pending_peers = []
        # This build's announced identity, sent in the join packet and compared
        # on the host side. Per-instance so a test (or a forked build) can
        # state a different version than the one on disk.
        self._mp_build = _mp_local_build()
        self._machine_tag = _machine_tag()
        self._match_started = False
        # Host session phases: lobby -> countdown -> playing. Clients read the
        # same phase from host match-state packets; no join ever starts play.
        self._session_phase = "lobby"
        self._countdown_left = 0.0
        self._room_state_last = 0.0
        # Countdown/fade are driven by the host's remaining time. Every player
        # is frozen locally until the host publishes session_phase=playing.
        self._intro_left = 0.0
        self._intro_armed = False
        self._intro_black = None
        self._intro_plate = None
        self.sock = None
        self.wire = None
        self.udp_sock = None
        self._udp_token = ""
        self._udp_peer_addr = None
        self._udp_active = False
        self._udp_nonce = None
        self._udp_pending_nonces = deque(maxlen=8)
        self._udp_acked_nonce = None
        self._udp_next_probe = 0.0
        self._udp_last_rx = 0.0
        self._udp_last_snapshot = 0.0
        self._udp_started_at = 0.0
        self._udp_probe_sent_at = 0.0
        self._udp_fallback_until = 0.0
        self._udp_puncher = None
        self._client_puncher = None
        self._udp_candidates = []
        self._udp_punch_until = 0.0
        self._udp_last_pong_at = 0.0
        self._udp_sent_cands = ()
        self._host_udp_worker = None
        self._client_udp_worker = None
        self._client_rudp = None
        self._client_rudp_inbox = deque(maxlen=128)
        self._client_rudp_lock = threading.Lock()
        self._udp_only_client = False
        self._udp_unproven_since = None
        self._udp_join_queue = deque(maxlen=16)
        self._udp_join_seen = {}
        self._udp_relay = None
        self._relay_code_active = False
        self._compact_share = False
        self._relay_routes = {}
        self._client_relay_addr = None
        self._client_relay_rid = 0
        self._client_relay_shim = None
        self.sess = None
        self.sim = None
        self.view = None
        self._peer_addr = None
        # Client render clock: advances at 60 Hz, clamped to the newest
        # snapshot tick, so remote motion interpolates smoothly between the
        # 20 Hz packets instead of stepping at packet rate.
        self._client_tick = 0.0
        self._latest_snap_tick = None
        self._latest_snap_at = 0.0
        self._latest_snap_rx = 0.0
        self.buf = b""
        self.seq = 0
        # Client-side connection diagnostics. These are kept separate from
        # gameplay state so stale/late telemetry can never affect simulation.
        self.net_telemetry = NetworkTelemetry()
        self._net_warning = ""
        self._reconnect_active = False
        self._reconnect_target = None
        self._reconnect_deadline = 0.0
        self._reconnect_next_attempt = 0.0
        self._reconnect_attempts = 0
        self._reconnect_connecting = False
        self._reconnect_restored = False
        self._tracer = None
        self._tracer_t = 0.0
        self._pending = []          # [(host, port)] to try next update
        # Which entry-panel field has the caret: "name" or "address". This used
        # to be a constant "address", so there was no way to reach any second
        # field at all -- and a panel with two text boxes and one of them
        # unreachable is worse than one box.
        self.selected_field = "address"
        # Top-level entry panel tab ("host" | "join") plus interactive hover
        # / paste / LAN discovery state.
        self.panel_tab = "host"
        self._prev_panel_tab = None
        self._tab_rects = {}
        self._paste_rect = None
        self._lan_join_rects = {}
        self._lan_broadcaster = None
        self._lan_scanner = None
        self._owns_lan_scanner = False
        self._allow_lan_broadcast = True
        self._hover_slide = {}
        self._last_hover_key = None
        self._ui_last_ms = -1
        self._paste_flash_until = 0
        # In-match chat. The composer is a mode, not a widget: while it is
        # open every key belongs to it, because a chat line typed over a live
        # match has to not also strafe and fire. Named _composing rather than
        # _chat_open so it cannot be confused with open_chat()/close_chat().
        self._composing = False
        self._chat_input = ""
        # Newest last: [age_frames, author, text].
        self._chat_messages = []
        # player_id -> seconds of respawn left, counted down locally between
        # the host's 2 Hz rules packets. See _sync_respawn.
        self._respawn = {}
        self._host_dead = set()
        # Slots the host says are down, from its own sim rather than from a
        # countdown. Drives whose corpse stays on the floor; see _down_ids.
        self._host_dead = set()
        # Host tick our death was seen on. A world sample older than this is
        # evidence from BEFORE the kill, so it must not clear the corpse;
        # nothing newer can be filtered out at all. See _alive_from_world.
        self._death_sample_tick = None
        # Who killed us last, for the ELIMINATED plate. Cleared on respawn.
        self._last_killer = None
        # Latched so the round-end sting plays once per round rather than on
        # every frame the round is still over.
        self._round_end_played = False
        # What the round that just ended paid, as (amount, kills, place, won),
        # latched at the same edge. Cached because draw() must not write to
        # disk, and the card stays up for three hundred frames.
        self._last_payout = None
        self._last_payout_breakdown = None
        # Milestone 2 combat feedback state (callout banner / kill confirm /
        # death recap). All timestamped on the engine wall clock (ms).
        self._callout = None
        self._kill_confirm = None
        self._death_recap = None
        self._dmg_dealt_life = {}
        self._dmg_taken_life = {}
        # player_id -> voted map key (host-owned tally, published in room
        # state). Cleared on every room reconfiguration/rematch.
        self._map_votes = {}
        self._postmatch_rects = {}
        self._postmatch_since = 0.0
        # peer_id -> monotonic time of their last accepted chat line, for the
        # per-player rate floor on the relay.
        self._peer_chat_last = {}
        # In-match menu. Networking keeps running while paused so sockets
        # never back up; only the local player's input is zeroed.
        self.paused = False
        self._pause_rects = {}
        self._wait_rects = {}
        self._lobby_rects = {}
        self._buy_open = False
        self._buy_rects = {}
        self._spectate_idx = 0
        # Hold-Tab standings overlay. Kept as a flag set on keydown and cleared
        # on keyup rather than read from the global key state, so a Tab that was
        # already down when the window gained focus cannot leave it stuck open.
        self._scoreboard = False
        self._local_firing_prev = False
        self._remote_firing_prev = {}
        self._grabbed = False
        self._rmb_down = False
        self._focus_lost = False
        # Client-side prediction. Own-character movement is applied locally
        # the instant the key is pressed and reconciled against the host,
        # instead of being drawn from the 100 ms-behind snapshot like
        # everybody else. This is the single biggest feel win in the arena.
        self._pred = None
        # A pending weapon-switch request, consumed by the next input packet.
        self._want_weapon = None
        # ...and "next weapon, whatever that is", from Q or the wheel.
        self._want_cycle = False
        # One-shot weapon drop ([G]) and floor weapon swap/pickup (tap [E]).
        self._want_drop = False
        self._want_pickup = False
        # Tactical utility throw ([F]) & cycle ([X]), AI bots, opt-in Warmup.
        self._want_throw = 0
        self._want_melee = False
        self._util_sel = 0
        self._bot_dir = None
        self._bot_count = 0
        self._lobby_overlay = False
        # Client-side 60 FPS defusal plant/defuse progress integrator.
        self._df_act_client = None
        # Short-lived HUD note (a refused switch, a dropped host). Seconds
        # remaining; 0 means nothing is being said.
        self._toast = ""
        self._toast_left = 0.0
        # Wall-clock of the last byte received from the host. None means
        # "never heard anything", which is also "not connected yet" -- the
        # silence watchdog must not fire before the first packet.
        self._last_recv = None
        # Authoritative events received from the host this frame.
        self._pending_events = []
        # Kill feed rows, newest last: [age_frames, killer, victim, weapon].
        self._killfeed = []
        # Scoreboard / mode / clock, as last reported by the host.
        self._match_state = {}
        # Invite state. A room code is the host's address in disguise; the
        # forwarding worker fills these in a moment after hosting starts.
        # code_prefix is chosen once per host session and reused for every
        # re-encode, so the flavour in front of the host cannot change while
        # they are reading it out (see net/roomcode.py PREFIX_POOL).
        self.room_code = ""
        self.join_token = ""
        self._resume_token = ""
        self.code_prefix = None
        self.share_host = ""
        self.share_port = 0
        self.forwarded = False
        self._port_verified = None
        self.forward_note = ""
        self._udp_public_ok = None
        self._tunnel_pending = False
        self._tunnel_active = False
        self._hamachi_active = False
        self._lan_only = False
        self._playit_active = False
        self._network_check_pending = False
        self._tunnel_proc = None
        # Guards _tunnel_proc/_host_token hand-off between the forwarding
        # worker and teardown, so a tunnel published during LEAVE is stopped.
        self._tunnel_lock = threading.Lock()
        self._host_token = None

    # ── panel ──

    def is_open(self):
        return self.mode != "closed"

    def session_phase(self):
        """Host-owned room phase, shared through match-state packets."""
        if self.mode == "hosting":
            return self._session_phase
        if self.mode == "playing":
            return (self._match_state or {}).get("session_phase", "lobby")
        return "lobby"

    def waiting_for_player(self):
        """True while the host's room is waiting for an explicit start."""
        return self.mode == "hosting" and self._session_phase == "lobby"

    def wants_menu_cursor(self):
        """True while the pointer belongs to the menu arrow, not the reticle.

        Host and joiner, deliberately. The old app.py test used
        waiting_for_player(), which is hardcoded to mode == "hosting", so a
        joiner sitting in the SAME frozen lobby was treated as being in live
        play: no arrow to click the team panels with, and a combat reticle
        floating over the MATCH LOBBY panel. input_frozen() already answers the
        right question for both sides -- nothing is aimable yet -- so the cursor
        follows it rather than following who happens to own the room.

        The pause menu also needs the arrow back to click RESUME / LEAVE MATCH.
        """
        if self.mode not in ("hosting", "playing"):
            return True
        if self.paused or self._buy_open or self._composing or getattr(self, "_howto", False):
            return True
        return self.input_frozen()

    def in_match_lobby(self):
        """Whether a connected player is still in the pre-game lobby."""
        if self.mode not in ("hosting", "playing"):
            return False
        ph = self.session_phase()
        return ph == "lobby" or (ph == "warmup" and self._lobby_overlay)

    def input_frozen(self):
        """No movement, firing, or switching until the host starts play."""
        if self.mode not in ("hosting", "playing"):
            return False
        ph = self.session_phase()
        if ph == "warmup":
            return bool(self._lobby_overlay)
        return ph != "playing"

    def _arm_intro(self, seconds=INTRO_SECONDS):
        """Start the host-synchronized countdown once per match start."""
        if self._intro_armed:
            return False
        self._intro_armed = True
        try:
            self._intro_left = max(0.0, min(INTRO_SECONDS, float(seconds)))
        except (TypeError, ValueError):
            self._intro_left = INTRO_SECONDS
        return True

    def _begin_countdown(self):
        """Host-only Start Match action. Joining alone never starts play."""
        if self.mode != "hosting" or self._session_phase not in ("lobby", "warmup"):
            return False
        seated_n = len(self.sim.players) if self.sim is not None else 1
        if not self.peers and seated_n < 2:
            self.status = "at least one other player must join first"
            return False
        blocked = self._unstartable_reason()
        if blocked:
            self.status = blocked
            return False
        was_warmup = (self._session_phase == "warmup")
        self._lobby_overlay = False
        if was_warmup and self.sim is not None:
            self.sim.warmup = False
            return self._host_reconfigure_room(
                self.map_name, self.mode_name, countdown=True)
        self._stop_lan_broadcast()
        self._session_phase = "countdown"
        self._match_started = False
        self._countdown_left = INTRO_SECONDS
        self._arm_intro(INTRO_SECONDS)
        self._acc = 0.0
        self._publish_room_state(force=True)
        self.status = "match starting"
        return True

    def _unstartable_reason(self):
        """Why START cannot run right now, or None when it can.

        A team match with an empty side is not a match at all. Round victory is
        "reach the score limit", so the side with nobody on it can never be
        reached and the round can only end by the five-minute clock expiring in
        a draw -- three players running around shooting each other while the
        scoreboard says they are teammates, which reads as broken rather than as
        unfair. The host has to notice, so the button notices for them.

        This deliberately does NOT forbid a lopsided-but-playable split (3 v 1):
        friends stacking together is the point of the feature, and both sides
        can still win it.
        """
        if self.sim is None:
            return None
        rules = self.sim.rules
        if rules.mode not in (AR.MODE_TDM, AR.MODE_DEFUSAL):
            return None
        counts = rules.team_counts()
        empty = [AR.TEAM_NAMES[t] for t in (AR.TEAM_IPA, AR.TEAM_KRAP)
                 if not counts.get(t)]
        if not empty:
            return None
        if len(empty) == 1:
            return "%s IS EMPTY - PICK A SIDE" % empty[0]
        return "NO TEAMS YET"

    def _lobby_roster(self):
        """Return the authoritative player list in slot order."""
        if self.sim is None:
            return []
        players = dict(self.sim.players)
        players.update(getattr(self.sim, "suspended_players", {}) or {})
        rows = []
        for pid, st in sorted(players.items()):
            name = st.get("nick") or P.default_name(pid)
            if pid in getattr(self.sim, "suspended_players", {}):
                name += " (REJOINING)"
            elif AR.is_bot_id(pid):
                name += " [BOT]"
            rows.append((pid, name))
        return rows

    # ── team choice ─────────────────────────────────────────────────────

    def _local_slot(self):
        """Which seat is ours. The host is always slot 0."""
        return self.sess.local_id if self.sess is not None else 0

    def _teams_table(self):
        """{player_id: TEAM_*} as the local side currently knows it.

        The host reads its own rules; a client reads the table the host
        published. Keys come back from JSON as strings, so both go through here
        rather than indexing wherever they happen to be and hoping.
        """
        if self.sim is not None:
            return dict(self.sim.rules.teams)
        out = {}
        for key, value in ((self._match_state or {}).get("teams") or {}).items():
            try:
                out[int(key)] = int(value)
            except (TypeError, ValueError):
                continue
        return out

    def _team_play(self):
        """True when this match assigns sides.

        The host knows from the sim it built; a client only learns the mode from
        the packets, and a lobby that guessed would offer team buttons for a
        free-for-all.
        """
        if self.sim is not None:
            return self.sim.rules.mode in (AR.MODE_TDM, AR.MODE_DEFUSAL)
        return (self._match_state or {}).get("mode") in (AR.MODE_TDM, AR.MODE_DEFUSAL)

    def _apply_team_pick(self, player_id, team):
        """Host side: seat a player where they asked. -> bool.

        Lobby only. Mid-round the teams are load-bearing: scores are banked per
        side, the round clock compares two fixed sides, and everyone is standing
        where their team's spawn put them. Flipping a player during a firefight
        would hand the other side a free kill and orphan the score he banked.
        """
        if self.sim is None or self._session_phase != "lobby":
            return False
        if not self.sim.pick_team(player_id, team):
            return False
        # Push it out immediately. The state packet runs on a slow cadence, and
        # a player who picks a side and sees nothing move concludes the button
        # is broken rather than that it worked and is waiting for a tick.
        self._publish_room_state(force=True)
        return True

    def request_team(self, team):
        """Ask to be seated on *team*. True means the request went out, not
        that it landed -- the host answers on the next state packet.

        A client changes nothing locally first. The host owns team assignment
        exactly as it owns ammo: a client that moved itself would be drawing a
        side its teammates cannot see, while friendly-fire suppression ran on
        the host's word, not his.
        """
        if team not in (AR.TEAM_IPA, AR.TEAM_KRAP):
            return False
        if not self.in_match_lobby():
            self.status = "teams are locked once the match starts"
            return False
        if self.mode == "hosting":
            return self._apply_team_pick(self._local_slot(), team)
        return self._send_reliable(P.make_team_pick(team))

    def _apply_map_vote(self, player_id, map_name):
        """Host side: record one player's postmatch map vote. -> bool.

        Validated against THIS mode's map list - a vote for a Defusal map
        in a TDM match (or any invented key) is dropped here, at the edge,
        exactly like a bogus team pick. Votes publish at once so every
        dossier tally moves without waiting for the next room-state beat.
        """
        if self.sim is None or map_name not in AR.maps_for_mode(self.mode_name):
            return False
        try:
            pid = int(player_id)
        except (TypeError, ValueError):
            return False
        votes = self.__dict__.setdefault("_map_votes", {})
        if votes.get(pid) == map_name:
            return True
        votes[pid] = map_name
        self._publish_room_state(force=True)
        return True

    def request_map_vote(self, map_name):
        """Cast our postmatch map vote (host records locally, client sends)."""
        if map_name not in AR.maps_for_mode(
                (self._match_state or {}).get("mode", self.mode_name)
                if self.sim is None else self.mode_name):
            return False
        if self.mode == "hosting":
            return self._apply_map_vote(self._local_slot(), map_name)
        self._my_map_vote = map_name
        return self._send_reliable(P.make_map_vote(map_name))

    def _apply_lobby_cmd(self, player_id, cmd):
        """Host side: a client's postmatch lobby intent.

        "rematch" is recorded as a vote for the current map (the tally the
        dossier shows), never as an order: only the host deploys, and only
        the host returns the room to the lobby. A client-sent "deploy" or
        "lobby" changes nothing.
        """
        if cmd == P.LOBBY_CMD_REMATCH:
            return self._apply_map_vote(player_id, self.map_name)
        return False

    def request_lobby_cmd(self, cmd):
        """Send a postmatch lobby intent (client) / act locally (host)."""
        if self.mode == "hosting":
            if cmd == P.LOBBY_CMD_REMATCH:
                winner = _postmatch.resolve_map_vote(
                    getattr(self, "_map_votes", {}),
                    AR.maps_for_mode(self.mode_name), self.map_name)
                return self._host_reconfigure_room(
                    winner, self.mode_name, countdown=True)
            if cmd == P.LOBBY_CMD_DEPLOY:
                winner = _postmatch.resolve_map_vote(
                    getattr(self, "_map_votes", {}),
                    AR.maps_for_mode(self.mode_name), self.map_name)
                return self._host_reconfigure_room(
                    winner, self.mode_name, countdown=True)
            if cmd == P.LOBBY_CMD_LOBBY:
                return self._host_return_to_lobby()
            return False
        return self._send_reliable(P.make_lobby_cmd(cmd))

    def _adopt_host_map(self, map_name):
        """Client side: adopt the host's published map (view + predictor).

        Used by the assign packet and by ordinary match-state packets, so a
        host map switch mid-session is picked up without a rejoin."""
        if map_name in AR.ARENAS and map_name != self.map_name:
            self.map_name = map_name
            self.view = make_view(map_name)
            self._pred = AR.Predictor(
                AR.build_move_walls(self.view.map_rows, map_name),
                PLAYER_SPEED, SPRINT_SPEED)
            self._df_act_client = None
            return True
        return False

    def _host_reconfigure_room(self, map_name=None, mode_name=None,
                               countdown=True):
        """Rebuild the hosted sim for a new map/mode, in place.

        Peer sockets, resume tokens, UDP state and the session object are
        untouched - only the sim (and the view built from it) is replaced,
        with every seated player re-seated by captured slot/nick/look and
        claimed teams re-applied. A fresh match_id is minted so payout
        credit keys can never collide with the previous match's rounds.
        With countdown=False the room lands in the lobby (host lobby
        chips); with True it goes straight to the synchronized countdown.
        """
        if self.mode != "hosting" or self.sim is None or self.sess is None:
            return False
        new_map = map_name if map_name in AR.ARENAS else self.map_name
        new_mode = mode_name if mode_name in AR.MODES else self.mode_name
        if new_map not in AR.maps_for_mode(new_mode):
            avail = AR.maps_for_mode(new_mode)
            new_map = avail[0] if avail else new_map
        old = self.sim
        seats = []
        roster = dict(getattr(old, "players", {}) or {})
        roster.update(getattr(old, "suspended_players", {}) or {})
        old_teams = dict(getattr(old.rules, "teams", {}) or {})
        old_claims = set(getattr(old.rules, "claims", set()) or set())
        for pid in sorted(roster):
            st = roster[pid] or {}
            seats.append((pid, st.get("nick") or P.default_name(pid),
                          st.get("look"), old_teams.get(pid),
                          pid in old_claims))
        if not seats:
            seats = [(0, self.play_name(), profile_store.equipped(), None, False)]
        sim = AR.ArenaSim(self.sess, AR.ARENAS[new_map],
                          score_limit=AR.score_limit_for(new_mode),
                          map_name=new_map, player_speed=PLAYER_SPEED,
                          sprint_speed=SPRINT_SPEED, mode=new_mode)
        sim.match_id = "%08x" % _rng_legacy.getrandbits(32)
        sim.auto_restart = False
        for pid, nick, look, team, claimed in seats:
            if AR.is_bot_id(pid):
                continue  # bots are re-seated by BotDirector below, not as peers
            sim.add_player(pid, nick, look)
            if claimed and team in (AR.TEAM_IPA, AR.TEAM_KRAP):
                sim.pick_team(pid, team)
        self.sim = sim
        self.map_name = new_map
        self.mode_name = new_mode
        self.sess.world = sim.snapshot_entities()
        self.view = make_view(new_map)
        self._local_firing_prev = False
        self._remote_firing_prev = {}
        self._map_votes = {}
        self._round_end_played = False
        self._last_payout = None
        self._last_payout_breakdown = None
        self._postmatch_since = 0.0
        self._postmatch_rects = {}
        if getattr(self, "_bot_count", 0) > 0:
            self._bot_dir = AR.BotDirector(sim)
            self._bot_count = self._bot_dir.set_count(self._bot_count, max_total=self.players)
        else:
            self._bot_dir = None
        self._acc = 0.0
        self._lobby_overlay = False
        if countdown:
            self._stop_lan_broadcast()
            self._session_phase = "countdown"
            self._match_started = False
            self._countdown_left = INTRO_SECONDS
            self._intro_armed = False
            self._arm_intro(INTRO_SECONDS)
            self.status = "match starting"
        else:
            self._session_phase = "lobby"
            self._match_started = False
            self._countdown_left = 0.0
            self._intro_left = 0.0
            self._intro_armed = False
            self.status = "waiting for players"
        self._publish_room_state(force=True)
        return True

    def _host_return_to_lobby(self):
        """Host action: fresh sim, room back in the pre-game lobby."""
        return self._host_reconfigure_room(
            self.map_name, self.mode_name, countdown=False)

    def _resolve_intermission_expiry(self):
        """Host side, once per parked expiry: votes decide the next room.

        No peers left -> back to the lobby rather than a countdown nobody
        will join. Otherwise the winning map (or the current one) deploys
        through the same reconfiguration path as a manual host action.
        """
        sim = self.sim
        if sim is None or not getattr(sim, "intermission_expired", False):
            return False
        if not self.peers and len(sim.players) < 2:
            sim.intermission_expired = False
            self._session_phase = "lobby"
            self._match_started = False
            self._map_votes = {}
            self.status = "waiting for players"
            self._publish_room_state(force=True)
            return True
        winner = _postmatch.resolve_map_vote(
            getattr(self, "_map_votes", {}),
            AR.maps_for_mode(self.mode_name), self.map_name)
        return self._host_reconfigure_room(winner, self.mode_name,
                                           countdown=True)

    def _host_set_bots(self, delta):
        """Host-only: add or remove AI bots in the lobby."""
        if self.mode != "hosting" or self.sim is None:
            return False
        if getattr(self, "_bot_dir", None) is None:
            self._bot_dir = AR.BotDirector(self.sim)
        want = max(0, min(7, int(getattr(self, "_bot_count", 0)) + int(delta)))
        self._bot_count = self._bot_dir.set_count(want, max_total=self.players)
        self.sess.world = self.sim.snapshot_entities()
        self.sess.broadcast()
        self._publish_room_state(force=True)
        return True

    def _host_toggle_warmup(self):
        """Host-only: toggle opt-in live Warmup Skirmish while waiting in lobby."""
        if self.mode != "hosting" or self.sim is None:
            return False
        if self._session_phase == "lobby":
            self._session_phase = "warmup"
            self.sim.warmup = True
            self._lobby_overlay = False
            self._acc = 0.0
            self.status = "warmup skirmish live ([L] lobby)"
        elif self._session_phase == "warmup":
            self._session_phase = "lobby"
            self.sim.warmup = False
            self._lobby_overlay = False
            self.status = "lobby ready"
        self._publish_room_state(force=True)
        return True

    def _move_player_to(self, player_id, team):
        """Host override: put somebody else on a side."""
        return self._apply_team_pick(player_id, team)

    def play_name(self):
        """The name to compete under. Always something drawable.

        Falls back to a minted callsign rather than an empty string. Joining
        anonymously is precisely the behaviour this system exists to stop, so
        the default has to be a name and not a blank -- a player can still
        retype it in the entry panel, and it is remembered from then on.
        """
        name = P.sanitize_name(self.player_name)
        if name:
            return name
        name = P.sanitize_name(mint_callsign())
        self.player_name = name
        return name

    def name_of(self, player_id):
        """Display name for a slot, as the host last reported it.

        One resolver for every name this screen draws. It reads the view's
        table rather than keeping its own copy, because the view is already
        fed from the host's rules packet every frame -- a second copy here
        would be one more thing to fall a packet behind.
        """
        if self.view is not None:
            return self.view.name_for(player_id)
        return P.default_name(player_id)

    def _publish_room_state(self, force=False):
        """Send lobby/countdown phase and roster on a small wall-clock cadence."""
        if self.sim is None or self.sess is None:
            return False
        now = time.monotonic()
        interval = (PLAY_ROOM_STATE_INTERVAL
                    if self._session_phase == "playing" else ROOM_STATE_INTERVAL)
        if not force and self.peers and now - self._room_state_last < interval:
            return False
        self._room_state_last = now
        state = self.sim.match_state()
        state["session_phase"] = self._session_phase
        state["room_capacity"] = self.players
        state["roster"] = self._lobby_roster()
        if self._session_phase == "countdown":
            state["countdown"] = self._countdown_left
        else:
            state["countdown"] = 0.0
        state["bot_count"] = int(getattr(self, "_bot_count", 0))
        state["scoreboard"] = self.sim.scoreboard()
        # Live map-vote tally + candidate list for the postmatch dossier.
        # Host-owned: clients only ever send a vote, never a tally.
        _cands = AR.maps_for_mode(self.mode_name)
        state["vote_maps"] = _cands
        state["map_votes"] = _postmatch.tally_votes(
            getattr(self, "_map_votes", {}), _cands)
        self._match_state = state
        # Most of these packets repeat the last one: clients run the
        # countdown locally and the sim's 2 Hz rules packet carries the
        # clock, so resending 7 times a second mostly filled slow relays
        # with backlog. Changes still go at once.
        # Respawn timers also tick locally on clients; ignore float churn.
        same = dict((k, v) for k, v in state.items()
                    if k not in ("countdown", "clock", "respawn"))
        if (not force and same == getattr(self, "_room_state_sent", None)
                and now - getattr(self, "_room_state_sent_at", 0.0) < 1.0):
            return False
        self._room_state_sent = same
        self._room_state_sent_at = now
        if not self.peers:
            return True
        return self.sess.send_match_state(state)

    def share_code(self):
        """Room code to hand out (relay short code, compact serverless code, or ``CODE@TOKEN``)."""
        if getattr(self, "_relay_code_active", False) and self.room_code:
            return self.room_code
        tok = getattr(self, "join_token", "")
        if (getattr(self, "_compact_share", False)
                and not getattr(self, "_playit_active", False)
                and self.room_code and tok and self.share_host and self.share_port):
            compact = roomcode.encode_compact(self.share_host, self.share_port, tok)
            if compact:
                return compact
        return "%s@%s" % (self.room_code, tok) if tok and self.room_code else self.room_code

    def room_code_ready(self):
        """True once the connection has SETTLED and the code is final.

        Hosting mints a code from the LAN address straight away, and a
        background worker then goes looking for something better -- Hamachi,
        then a router mapping, then a public tunnel. Until that search
        finishes the code can still be replaced, so showing it early meant
        the host read a code out loud that was already wrong by the time the
        friend typed it.

        So the rule is: no code while searching, checking, or connecting;
        the code appears the moment the status settles, whichever way that
        went (LAN-only is a settled answer -- it is a worse address, not a
        provisional one).
        """
        if not self.room_code:
            return False
        return not (self._network_check_pending or self._tunnel_pending)

    def open_panel(self):
        self.mode = "panel"
        self.status = ""
        self.players = min(self.players, self.max_players())
        udp_punch.resolve_stun_servers_async()

    def max_players(self):
        """Seat cap for the selected map, clamped to the hard maximum."""
        return max(2, min(MAX_PLAYERS, AR.max_players(self.map_name)))

# ── starting a match ──

    def host_net_modes(self):
        return ANDROID_NET_MODES if tcp_tunnel.is_android_runtime() else self.NET_MODES

    def host_net_note(self, net_mode=None):
        mode = self.net_mode if net_mode is None else net_mode
        table = ANDROID_NET_NOTES if tcp_tunnel.is_android_runtime() else self.NET_NOTES
        return table.get(mode, self.NET_NOTES[mode])

    def host_net_guide(self, net_mode=None):
        mode = self.net_mode if net_mode is None else net_mode
        table = ANDROID_NET_GUIDES if tcp_tunnel.is_android_runtime() else self.NET_GUIDES
        return table.get(mode, self.NET_GUIDES[mode])

    def request_host(self, port=None):
        """Begin listening. The socket opens in update() rather than here,
        so a failure surfaces as a status line the player can read instead
        of an exception thrown out of a click handler."""
        self._teardown()
        # Enforce the selected map's seat cap even if the panel was never
        # redrawn after a map change.
        self.players = min(self.players, self.max_players())
        # `port is None` means "use the default"; an explicit 0 means
        # "ephemeral". `port or DEFAULT_PORT` conflated the two, so a caller
        # asking for an ephemeral port silently got the default and could
        # collide with whatever already held it.
        if self.net_mode == NET_PLAYIT and not self.playit_address.strip():
            if tcp_tunnel.is_android_runtime():
                self.status = (
                    "playit.gg daemon is desktop-only; paste an external "
                    "TCP+UDP address or use LAN/UDP")
                return
            # No address yet: claim the bundled agent and find its tunnels.
            if not self._playit_setup:
                self._playit_setup = True
                self.status = "setting up playit.gg..."
                threading.Thread(target=self._playit_setup_worker,
                                 args=(DEFAULT_PORT if port is None else port,),
                                 daemon=True).start()
            return
        if (self.net_mode == NET_PLAYIT
                and not tcp_tunnel.is_android_runtime()
                and playit_agent.load_secret()):
            threading.Thread(target=playit_agent.start_agent,
                             args=(playit_agent.load_secret(),), daemon=True).start()
        self._pending = [("host", DEFAULT_PORT if port is None else port)]
        self.status = "starting..."

    def _playit_setup_worker(self, port):
        def status(text):
            self.status = text
        try:
            address = playit_agent.setup(
                port, status, lambda: self.net_mode != NET_PLAYIT or self.mode != "panel")
        except Exception as exc:
            address = ""
            self.status = "playit setup failed: %s" % (exc,)
        self._playit_setup = False
        if address and self.net_mode == NET_PLAYIT and self.mode == "panel":
            self.playit_address = address
            settings_store.set_playit_address(address)
            self._pending.append(("host", port))

    def request_join(self, text=None):
        if text is not None:
            self.address = text
        # A room code is an address in disguise; try it first, then fall
        # back to a raw host / host:port / tunnel URL. Preserve the private
        # resume secret only when the player is reusing the same room invite.
        # An optional "@TOKEN" suffix is the host's join secret.
        previous_room_token = getattr(self, "_join_token", None)
        addr_text, _, tok = (self.address or "").rpartition("@")
        if not addr_text:
            addr_text, tok = tok, ""
        new_room_token = P.clean_token(tok) or None
        if new_room_token != previous_room_token:
            self._resume_token = ""
        self._join_token = new_room_token
        # "TCP+UDP": a host whose datagrams arrive on a separate tunnel.
        addr_text, _, udp_text = addr_text.partition("+")
        self._udp_override = parse_addr(udp_text) if udp_text.strip() else None
        self._reconnect_active = False
        self._reconnect_connecting = False
        self._reconnect_target = None
        self._reconnect_deadline = 0.0
        compact = roomcode.decode_compact(addr_text) if not tok else None
        if compact is not None:
            host, port, compact_tok = compact
            if compact_tok != previous_room_token:
                self._resume_token = ""
            self._join_token = compact_tok
        else:
            decoded = roomcode.decode(addr_text)
            if decoded is not None:
                host, port = decoded
            elif udp_relay.is_short_code(addr_text):
                relay_cfg = udp_relay.configured_relay_addr(settings_store.relay_server())
                if relay_cfg is None:
                    self.status = "short room codes need a relay server (ACA_MP_RELAY)"
                    return False
                short_body = udp_relay.normalize_short_code(addr_text)
                if not short_body:
                    self.status = "invalid room code"
                    return False
                self._teardown()
                udp_punch.resolve_stun_servers_async()
                self._pending = [("join_relay", (relay_cfg, short_body))]
                self.status = "resolving room %s..." % addr_text.strip().upper()
                return True
            else:
                host, port = parse_addr(addr_text)
        if not host:
            self.status = "type a room code or address first"
            return False
        if not _allow_self_join() and _is_own_host_target(host):
            self.status = "cannot join a match hosted on this PC"
            return False
        self._teardown()
        udp_punch.resolve_stun_servers_async()
        self._pending = [("join", (host, port))]
        self.status = "connecting to %s:%d..." % (host, port)
        return True

    def _send_reliable(self, obj):
        """Client-side reliable send: prefers direct P2P RUDP, falls back to TCP."""
        if obj is None:
            return False
        if (self._udp_active and self._client_rudp is not None
                and self.udp_sock is not None and self._udp_peer_addr is not None):
            if self._client_rudp.send(obj, self.udp_sock, self._udp_peer_addr):
                return True
        if self.wire is not None:
            ok = self.wire._send(obj)
            self.wire.flush()
            return ok
        return False

    def _bind_listener(self, port):
        """Bind the first free TCP port at or after *port*.

        SO_REUSEADDR is deliberately NOT set. On Windows it lets a second
        process "bind" a port another process is already listening on, so
        the new host silently receives nothing and every joiner gets
        "actively refused" - a maddening, invisible failure. Letting the
        bind raise and stepping to the next port instead is honest, and
        costs nothing because the room code carries whichever port we land
        on. (The match port is deliberately NOT the lobby master's 27015, so
        a running lobby can never be mistaken for a match listener - but a
        leftover host from an earlier session is still how a port gets
        stolen, and stepping forward handles it.)

        *port* 0 means "any free port" (ephemeral), which tests use.
        """
        candidates = [0] if port == 0 else [port + i for i in range(12)]
        last_exc = None
        for cand in candidates:
            srv = socket.socket()
            try:
                srv.bind(("0.0.0.0", cand))
                srv.listen(max(self.players, 32))
                srv.setblocking(False)
                return srv
            except OSError as exc:
                last_exc = exc
                try:
                    srv.close()
                except OSError:
                    pass
        raise last_exc

    def _start_hosting(self, port):
        # Release any shared LAN scanner while hosting so we never pile up
        # unread beacons or compete for UDP 27018 with a second local window.
        _disc.close_shared_lan_scanner()
        self._lan_scanner = None
        self._owns_lan_scanner = False
        srv = self._bind_listener(port)
        self.srv = srv
        bound_port = srv.getsockname()[1]
        self.udp_srv = None
        self._udp_peers_by_token = {}
        try:
            udp_srv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            udp_srv.bind(("0.0.0.0", bound_port))
            udp_srv.setblocking(False)
            udp_punch.disable_udp_connreset(udp_srv)
            UDP.tune_udp_socket(udp_srv)
            self.udp_srv = udp_srv
            self._host_udp_worker = UDP.UdpEndpointWorker(
                udp_srv, self._handle_host_udp_datagram, name="mp-host-udp")
        except OSError:
            try:
                udp_srv.close()
            except (OSError, UnboundLocalError):
                pass
        # Fanout, not a single wire: the roster grows while the match runs,
        # so the session needs a live list of sockets, not one socket.
        self.sess = MatchSession(Fanout(lambda: self.peers), is_host=True,
                                 local_id=0)
        self.sim = AR.ArenaSim(self.sess, AR.ARENAS[self.map_name],
                                 score_limit=AR.score_limit_for(self.mode_name),
                                 map_name=self.map_name,
                                 player_speed=PLAYER_SPEED,
                                 sprint_speed=SPRINT_SPEED,
                                 mode=self.mode_name)
        # A fresh session identity per hosting run. The round-payout log keys
        # on it, so re-hosting the same map cannot re-credit rounds somebody
        # was already paid for, and a client that rejoins gets a new one.
        self.sim.match_id = "%08x" % _rng_legacy.getrandbits(32)
        # The hosted sim never blind-restarts at intermission expiry: this
        # screen resolves map votes / rematch / lobby first (see
        # _resolve_intermission_expiry). Standalone sims keep auto_restart.
        self.sim.auto_restart = False
        self._map_votes = {}
        # The host wears its own purchased loadout through the same seat call
        # a peer uses, so there is no separate "the host looks like the host"
        # path that could drift from what the host is actually wearing.
        self.sim.add_player(0, self.play_name(), profile_store.equipped())
        self.sess.world = self.sim.snapshot_entities()
        self.view = make_view(self.map_name)
        self._local_firing_prev = False
        self._remote_firing_prev = {}
        self._pending_peers = []
        self._reconnect_reservations = {}
        self._match_started = False
        self._session_phase = "lobby"
        self._countdown_left = 0.0
        self._room_state_last = 0.0
        self._intro_left = 0.0
        self._intro_armed = False
        self.mode = "hosting"
        self.status = "waiting for players"
        self._host_token = object()
        # A code from the LAN IP exists immediately, so there is always
        # something to share; the worker upgrades it to the public address
        # once the router mapping is up. Skipped for port 0 (ephemeral),
        # which only tests use - we must not hit real routers from a test.
        bound = srv.getsockname()[1]
        self._udp_public_ok = self.udp_srv is not None
        self.share_port = bound
        # One flavour for the whole session: the LAN code and the public code
        # this worker may replace it with must share a prefix, or the host
        # reads out one code and the card shows another.
        self.code_prefix = roomcode.random_prefix()
        # ACA_MP_DEV_TOKEN pins the token so tools/mp_arena_duo.py can hand
        # its joiner the matching CODE@TOKEN (dev only).
        self.join_token = (P.clean_token(os.environ.get("ACA_MP_DEV_TOKEN", ""))
                           or secrets.token_hex(JOIN_TOKEN_BYTES).upper())
        self.share_host = portmap.local_ip()
        self.room_code = roomcode.encode(self.share_host, bound,
                                         prefix=self.code_prefix)
        self._allow_lan_broadcast = (port != 0)
        self._compact_share = (port != 0)
        self._lan_only = self.net_mode == NET_LAN
        # playit.gg: the player runs the agent with tunnels to this port, so
        # the public address is final. Free accounts get TCP and UDP as two
        # tunnels ("TCP+UDP" in the field); the code carries both so joiners
        # send datagrams to the UDP tunnel.
        self._playit_active = self.net_mode == NET_PLAYIT
        if self._playit_active:
            tcp_text, _, udp_text = self.playit_address.partition("+")
            self.share_host, self.share_port = parse_addr(tcp_text)
            self.room_code = "%s:%d" % (self.share_host, self.share_port)
            if udp_text.strip():
                self.room_code += "+%s:%d" % parse_addr(udp_text)
            self.forwarded = True
            settings_store.set_playit_address(self.playit_address)
        self._network_check_pending = port != 0 and not (
            self._lan_only or self._playit_active)
        self._udp_puncher = (
            udp_punch.StunPuncher(
                self.udp_srv, enable_stun=(port != 0 and not self._lan_only))
            if self.udp_srv is not None else None)
        relay_cfg = udp_relay.configured_relay_addr(settings_store.relay_server())
        self._udp_relay = None
        self._relay_code_active = False
        self._compact_share = False
        self._relay_routes = {}
        if (relay_cfg is not None and self.udp_srv is not None
                and port != 0 and not self._lan_only and not self._playit_active):
            self._udp_relay = udp_relay.UdpRelayClient(
                relay_cfg, self.udp_srv,
                prefix=self.code_prefix, token=self.join_token)
            init_cands = self._udp_puncher.candidates() if self._udp_puncher else ()
            self._udp_relay.pump(candidates=init_cands)
        if self._network_check_pending:
            threading.Thread(target=self._begin_forwarding,
                             args=(bound, self._host_token), daemon=True).start()
        self._tick_lan_broadcast()

    def _begin_forwarding(self, bound, host_token):
        """Choose the best reachable address: Hamachi, router, then tunnel.

        Hamachi is checked first because it already provides a private virtual
        network and does not need public port forwarding. This runs off the
        render thread; stale workers cannot replace an invite for a later host.
        """
        try:
            hamachi_ip = portmap.hamachi_ipv4()
        except Exception:
            hamachi_ip = None
        if self._host_token is not host_token:
            return
        code = (roomcode.encode(hamachi_ip, bound, prefix=self.code_prefix)
                if hamachi_ip else "")
        if code:
            if not getattr(self, "_relay_code_active", False):
                self.share_host = hamachi_ip
                self.room_code = code
            self._hamachi_active = True
            if self._udp_puncher is not None:
                self._udp_puncher.add_extra((hamachi_ip, bound))
            self.forwarded = False
            self._udp_public_ok = getattr(self, "udp_srv", None) is not None
            self.forward_note = "Hamachi overlay ready."
            self._network_check_pending = False
            return

        try:
            res = portmap.open_port(
                bound, bound, lifetime=7200,
                description="Call of Acaristan arena",
                include_udp=getattr(self, "udp_srv", None) is not None)
        except Exception as exc:
            res = None
            router_error = "port mapping failed: %s" % (exc,)
        else:
            router_error = ((getattr(res, "error", "") or
                             getattr(res, "guidance", "")) if res else
                            "router did not allow automatic port forwarding")

        if self._host_token is not host_token:
            return
        if res is not None and res.ok:
            self._udp_public_ok = (getattr(res, "udp_ok", None)
                                  if getattr(self, "udp_srv", None) is not None
                                  else False)
            ext_port = getattr(res, "external_port", None) or bound
            router_ext = res.external_ip
            if router_ext and portmap.is_private(router_ext):
                # Router's own WAN IP is private (Double NAT / ISP CGNAT):
                # forwarding on this inner router can never open the outer NAT.
                router_error = (
                    "Double NAT / CGNAT detected (router WAN %s is private); "
                    "trying a public relay" % router_ext)
            else:
                ext = router_ext or portmap.public_ip()
                if ext and not portmap.is_private(ext):
                    # Verify that the live listening socket actually accepts
                    # external TCP connections before claiming "Internet ready".
                    verified = portmap.verify_tcp_reachable(
                        ext_port, external_ip=ext)
                    if self._host_token is not host_token:
                        return
                    if verified is True or (verified is None and bool(router_ext)):
                        code = roomcode.encode(ext, ext_port,
                                               prefix=self.code_prefix)
                        if code:
                            if not getattr(self, "_relay_code_active", False):
                                self.share_host = ext
                                self.share_port = ext_port
                                self.room_code = code
                            self.forwarded = True
                            self._port_verified = (verified is True)
                            if self._udp_puncher is not None:
                                self._udp_puncher.add_extra((ext, ext_port))
                            if self._udp_public_ok is False:
                                self.forward_note = (
                                    "TCP port forwarded; UDP unavailable, using fallback")
                            elif not self._port_verified:
                                self.forward_note = (
                                    "Router mapped port %d (external check unavailable)"
                                    % ext_port)
                            self._network_check_pending = False
                            return
                    if verified is False:
                        router_error = (
                            "router accepted UPnP, but port %d is unreachable "
                            "from the internet (Double NAT / CGNAT / firewall)"
                            % ext_port)
                    else:
                        router_error = (
                            "router reported no public WAN IP and external "
                            "port check was unavailable; trying a public relay")
                else:
                    router_error = (
                        "router mapping exists but no public IPv4 is reachable; "
                        "trying a TCP tunnel")

        if not tcp_tunnel.tunnels_supported():
            msg = (
                "WAN tunnels are desktop-only on Android; "
                "use LAN, hotspot, or router UPnP"
            )
            self.forward_note = "%s; %s" % (
                router_error or "router port forwarding unavailable", msg)
            self._network_check_pending = False
            self.status = msg
            return

        self._tunnel_pending = True
        try:
            # Bundled raw-TCP bore first; configured ngrok is a fallback.
            endpoint, proc, tunnel_note = tcp_tunnel.start_tunnel(
                bound, cancelled=lambda: self._host_token is not host_token)
        except Exception as exc:
            endpoint, proc = None, None
            tunnel_note = "could not start a public TCP tunnel: %s" % (exc,)
        with self._tunnel_lock:
            stale = self._host_token is not host_token
            if not stale and endpoint:
                self._tunnel_proc = proc
        if stale:
            tcp_tunnel.stop_process(proc)
            return
        self._tunnel_pending = False
        if endpoint:
            host, port = endpoint
            self._tunnel_active = True
            self.forwarded = True
            self._udp_public_ok = False
            if not getattr(self, "_relay_code_active", False):
                self.share_host = host
                self.share_port = port
                self.room_code = "%s:%d" % endpoint
            self.forward_note = "Public TCP tunnel ready (%s)." % tunnel_note
            self._network_check_pending = False
            return

        tunnel_error = tcp_tunnel.explain_error(tunnel_note)
        self.forward_note = "%s; %s" % (
            router_error or "router port forwarding unavailable",
            tunnel_error or "public TCP tunnel unavailable")
        self._network_check_pending = False
        self.status = tunnel_error

    def _connect_socket(self, host, port):
        """Open a TCP connection, retrying loopback for a private target.

        Returns (sock, address_used). A host's own LAN address can be
        unroutable from the same machine - a VPN or Hyper-V adapter, or
        local_ip() having picked the wrong interface - while 127.0.0.1
        always reaches a listener bound to 0.0.0.0. That matters because
        "host and join on one PC" is the most common way people test. Only
        private targets get the retry, so a public address is never
        silently swapped for loopback.
        """
        if not _allow_self_join() and _is_own_host_target(host):
            raise OSError("cannot join a match hosted on this PC")
        candidates = [host]
        if _allow_self_join() and host != "127.0.0.1" and portmap.is_private(host):
            candidates.append("127.0.0.1")
        last = None
        for cand in candidates:
            sock = socket.socket()
            sock.settimeout(5.0)       # tolerate DNS + relay handshake without hanging
            try:
                sock.connect((cand, port))
                return sock, cand
            except OSError as exc:
                last = exc
                try:
                    sock.close()
                except OSError:
                    pass
        raise last

    def _start_client_udp(self, token):
        """Start probing the same host port over UDP; TCP stays as fallback."""
        token = P.clean_token(token)
        old_worker = getattr(self, "_client_udp_worker", None)
        if old_worker is not None:
            old_worker.stop()
            self._client_udp_worker = None
        old = getattr(self, "udp_sock", None)
        if old is not None:
            try:
                old.close()
            except OSError:
                pass
        self.udp_sock = None
        self._udp_token = token
        self._udp_peer_addr = None
        self._udp_active = False
        self._udp_nonce = None
        self._udp_pending_nonces = deque(maxlen=8)
        self._udp_acked_nonce = None
        self._udp_last_rx = 0.0
        self._udp_last_snapshot = 0.0
        self._udp_started_at = time.monotonic()
        self._udp_probe_sent_at = 0.0
        self._udp_fallback_until = 0.0
        self._udp_last_priv_probe = 0.0
        self._client_puncher = None
        self._udp_candidates = []
        self._udp_punch_until = 0.0
        self._udp_last_pong_at = 0.0
        self._udp_sent_cands = ()
        if not token or self.sock is None:
            return False
        try:
            remote = self.sock.getpeername()
            udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            udp_sock.bind(("0.0.0.0", 0))
            udp_sock.setblocking(False)
            udp_punch.disable_udp_connreset(udp_sock)
            UDP.tune_udp_socket(udp_sock)
            self.udp_sock = udp_sock
            self._client_rudp = RUDP.ReliableUdpChannel(token)
            with self._client_rudp_lock:
                self._client_rudp_inbox.clear()
            override = getattr(self, "_udp_override", None)
            if override:
                # Resolved once, so host replies match the address check.
                self._udp_peer_addr = socket.getaddrinfo(
                    override[0], override[1], socket.AF_INET,
                    socket.SOCK_DGRAM)[0][4][:2]
            else:
                self._udp_peer_addr = (remote[0], int(self._peer_addr[1]))
            self._udp_candidates = udp_punch.merge_candidates(
                (), (self._udp_peer_addr,))
            # Direct P2P STUN + candidate exchange lets clients punch past
            # TCP-only relays (e.g. bore.pub) straight to the host's UDP port.
            enable_stun = not portmap.is_private(remote[0])
            self._client_puncher = udp_punch.StunPuncher(
                udp_sock, enable_stun=enable_stun)
            self._udp_punch_until = time.monotonic() + 10.0
            self._client_udp_worker = UDP.UdpEndpointWorker(
                udp_sock, self._handle_client_udp_datagram, name="mp-client-udp")
        except (OSError, TypeError, IndexError, ValueError):
            if self._client_udp_worker is not None:
                self._client_udp_worker.stop()
                self._client_udp_worker = None
            if self.udp_sock is not None:
                try:
                    self.udp_sock.close()
                except OSError:
                    pass
            self.udp_sock = None
            self._udp_peer_addr = None
            return False
        self._send_client_udp_candidates()
        self._send_udp_probe()
        return True

    def _send_client_udp_candidates(self):
        """Publish this client's UDP candidates over the authenticated TCP link."""
        if self.wire is None or self._client_puncher is None:
            return False
        cands = self._client_puncher.candidates()
        if not cands or cands == self._udp_sent_cands:
            return False
        msg = P.make_udp_candidates(cands)
        if msg is None:
            return False
        self._udp_sent_cands = cands
        self.wire._send(msg)
        self.wire.flush()
        return True

    def _send_host_udp_candidates(self, peer):
        """Publish this host's UDP candidates to one seated peer over TCP."""
        if self._udp_puncher is None or peer is None or peer.wire is None:
            return False
        cands = self._udp_puncher.candidates()
        if not cands or cands == peer.udp_cands_sent:
            return False
        msg = P.make_udp_candidates(cands)
        if msg is None:
            return False
        peer.udp_cands_sent = cands
        peer.wire._send(msg)
        peer.wire.flush()
        return True

    def _send_udp_probe(self, target=None):
        """Send a fresh token-authenticated path probe and remember its nonce."""
        if (getattr(self, "udp_sock", None) is None
                or not getattr(self, "_udp_token", "")):
            return False
        if target is not None:
            targets = (target,)
        elif self._udp_active and self._udp_peer_addr is not None:
            targets = (self._udp_peer_addr,)
        else:
            targets = tuple(self._udp_candidates) or (
                (self._udp_peer_addr,) if self._udp_peer_addr is not None else ())
        if not targets:
            return False
        nonce = secrets.randbits(32)
        packet = UDP.encode_datagram(P.make_udp_hello(self._udp_token, nonce))
        if packet is None:
            return False
        sent_any = False
        for addr in targets:
            try:
                self.udp_sock.sendto(packet, addr)
                sent_any = True
            except OSError:
                pass
        if not sent_any:
            return False
        self._udp_nonce = nonce
        self._udp_pending_nonces.append(nonce)
        now = time.monotonic()
        self._udp_probe_sent_at = now
        if self._udp_active:
            gap = 2.0
        elif now < self._udp_punch_until:
            gap = 0.08 if now - self._udp_started_at < 2.0 else 0.25
        else:
            gap = 2.0
        self._udp_next_probe = now + gap
        return True

    def _request_udp_fallback(self):
        """Tell the host reliably to resume TCP snapshots after UDP stalls."""
        now = time.monotonic()
        if (not self._udp_active and self._udp_fallback_until
                and now < self._udp_fallback_until):
            return
        nonce = self._udp_acked_nonce or self._udp_nonce
        if nonce is not None and self.wire is not None:
            self.wire._send(P.make_udp_fallback(self._udp_token, nonce))
        if self._udp_active:
            self.net_telemetry.reset_rtt()
        self._udp_active = False
        self._udp_fallback_until = now + UDP.UDP_FALLBACK_RETRY
        self._udp_next_probe = self._udp_fallback_until

    def _handle_client_udp_datagram(self, data, address):
        """Authenticate and ingest one host datagram (worker or pump)."""
        now = time.monotonic()
        if udp_relay.is_relay_packet(data):
            unwrapped = udp_relay.unwrap_relay(data)
            if (unwrapped is not None and self._client_relay_rid
                    and unwrapped[0] == self._client_relay_rid):
                self._handle_client_udp_datagram(
                    unwrapped[1], udp_relay.relay_vaddr(unwrapped[0]))
            return
        if udp_punch.is_stun_packet(data):
            if (self._client_puncher is not None
                    and self._client_puncher.handle_packet(data, address, now)):
                self._send_client_udp_candidates()
            return
        raw = UDP.decode_datagram(data)
        if raw is None:
            return
        ack = P.parse_udp_ack(raw, expected_token=self._udp_token)
        if ack is not None:
            _token, nonce, _tick = ack
            if nonce in self._udp_pending_nonces:
                # Authenticated by 128-bit token + client nonce: latch the
                # winning direct/relay candidate address (preferring LAN/private).
                if (not self._udp_active
                        or self._udp_peer_addr is None
                        or (portmap.is_private(address[0])
                            and not portmap.is_private(self._udp_peer_addr[0]))):
                    self._udp_peer_addr = address
                if not self._udp_active:
                    self._udp_started_at = now
                    self._udp_last_snapshot = now
                    if self._client_rudp is None and self._udp_token:
                        self._client_rudp = RUDP.ReliableUdpChannel(self._udp_token)
                    if self.sess is not None:
                        with self.sess._buf_lock:
                            self.sess._buf.interp_delay = min(
                                self.sess._buf.interp_delay, 0.022)
                    self.net_telemetry.reset_rtt()
                    self._udp_active = True
                self._udp_acked_nonce = nonce
                self._udp_pending_nonces = deque(
                    (n for n in self._udp_pending_nonces if n != nonce), maxlen=8)
                self._udp_last_rx = now
                self._last_recv = now
            elif nonce == 0 and not self._udp_active:
                self._udp_candidates = udp_punch.merge_candidates(
                    (address,), self._udp_candidates)
                self._send_udp_probe(target=address)
            return
        if not UDP.token_matches(raw.get("u"), self._udp_token):
            return
        if RUDP.is_rudp_packet(raw):
            if self._udp_active and address != self._udp_peer_addr:
                return
            self._udp_last_rx = now
            self._last_recv = now
            if self._client_rudp is None:
                self._client_rudp = RUDP.ReliableUdpChannel(self._udp_token)
            delivered = self._client_rudp.on_packet(
                raw, (self._client_relay_shim
                      if udp_relay.is_relay_vaddr(address) and self._client_relay_shim is not None
                      else self.udp_sock),
                address, now)
            for obj in delivered:
                if P.parse_events(obj) is not None and self.sess is not None:
                    self.sess._accept_events(obj)
                else:
                    with self._client_rudp_lock:
                        self._client_rudp_inbox.append(obj)
            return
        pong = P.parse_pong(raw)
        if pong is not None:
            if address == self._udp_peer_addr:
                self._udp_last_rx = now
                self._last_recv = now
                if self.net_telemetry.accept_pong(pong, now):
                    self._udp_last_pong_at = now
            return
        if self._udp_active and address != self._udp_peer_addr:
            return
        parsed = P.parse_snapshot(raw)
        if parsed is None or self.sess is None:
            return
        self._udp_last_rx = now
        self._last_recv = now
        if self.sess._accept_snapshot(raw):
            if not self._udp_active:
                self._udp_peer_addr = address
                self._udp_started_at = now
                self._udp_last_pong_at = 0.0
                self.net_telemetry.reset_rtt()
            self._udp_active = True
            self._udp_fallback_until = 0.0
            self._udp_last_snapshot = now
            self.net_telemetry.note_snapshot(parsed[0], now=now)

    def _pump_udp_client(self):
        """Receive and authenticate host snapshots/probes without blocking."""
        udp_sock = getattr(self, "udp_sock", None)
        if udp_sock is None or not self._udp_token:
            return
        now = time.monotonic()
        if self._client_puncher is not None:
            self._client_puncher.pump(now)
            self._send_client_udp_candidates()
        worker = getattr(self, "_client_udp_worker", None)
        if worker is not None:
            if not worker.drain_once():
                self._request_udp_fallback()
                return
        else:
            for _ in range(UDP.MAX_DATAGRAMS_PER_PUMP):
                try:
                    data, address = udp_sock.recvfrom(UDP.MAX_DATAGRAM_BYTES + 1)
                except (BlockingIOError, InterruptedError):
                    break
                except ConnectionResetError:
                    continue
                except OSError:
                    self._request_udp_fallback()
                    return
                self._handle_client_udp_datagram(data, address)

        if self.sess is not None:
            tick, rx_at = self.sess.latest_snapshot_info()
            if tick is not None:
                is_newer = (
                    self._latest_snap_tick is None
                    or tick == self._latest_snap_tick
                    or self.sess._seq_after(tick, self._latest_snap_tick)
                )
                if is_newer and tick != self._latest_snap_tick:
                    self._latest_snap_tick = tick
                    self._latest_snap_at = now
                    self._latest_snap_rx = rx_at
                    ents = self.sess.latest_entities()
                    if ents is not None:
                        self._reconcile_local(ents)

        now = time.monotonic()
        if (self._udp_active and self._client_rudp is not None
                and self._udp_peer_addr is not None):
            self._client_rudp.pump_retransmit(
                (self._client_relay_shim
                 if udp_relay.is_relay_vaddr(self._udp_peer_addr)
                 and self._client_relay_shim is not None
                 else udp_sock),
                self._udp_peer_addr, now,
                rtt_ms=self.net_telemetry._rtt)
        # If active on a public address while a LAN/VPN private candidate exists,
        # briefly probe the private candidate to auto-upgrade to < 1 ms LAN UDP.
        if (self._udp_active and self._udp_peer_addr is not None
                and not portmap.is_private(self._udp_peer_addr[0])
                and now - self._udp_started_at < 3.5
                and now - getattr(self, "_udp_last_priv_probe", 0.0) >= 0.35):
            priv = [c for c in self._udp_candidates if portmap.is_private(c[0])]
            if priv:
                self._udp_last_priv_probe = now
                for addr in priv:
                    self._send_udp_probe(target=addr)
        stale_lim = (UDP.UDP_STALE_SECONDS if self.session_phase() == "playing"
                     else UDP.UDP_LOBBY_STALE_SECONDS)
        if not self._udp_only_client:
            if self._udp_active and now - self._udp_last_rx > stale_lim:
                self._request_udp_fallback()
            elif (not self._udp_active and self._udp_acked_nonce is not None
                  and now - self._udp_probe_sent_at > UDP.UDP_STALE_SECONDS
                  and not self._udp_fallback_until):
                # The host heard us but no authenticated snapshot came back. Ask
                # over TCP for compatibility mode rather than waiting frozen.
                self._request_udp_fallback()
            if self._udp_fallback_until:
                if now >= self._udp_fallback_until:
                    self._udp_fallback_until = 0.0
                    self._send_udp_probe()
            elif now >= self._udp_next_probe:
                self._send_udp_probe()

    def _try_udp_direct_join(self, host, port, timeout=0.9):
        """Try joining directly over pure UDP (zero TCP socket).

        Returns (udp_sock, server_addr, assign_dict, kick_reason_or_None).
        """
        if not _allow_self_join() and _is_own_host_target(host):
            return None, None, None, "cannot join a match hosted on this PC"
        try:
            infos = socket.getaddrinfo(host, int(port), socket.AF_INET,
                                       socket.SOCK_DGRAM)
            target = infos[0][4][:2]
        except OSError:
            return None, None, None, None
        nonce = secrets.randbits(32)
        join_msg = P.make_join_match(
            self.map_name, self.play_name(), profile_store.equipped(),
            token=getattr(self, "_join_token", None),
            resume=getattr(self, "_resume_token", None),
            version=self._mp_build[0], build=self._mp_build[1],
            machine=self._machine_tag)
        pkt = UDP.encode_datagram(P.make_udp_join(join_msg, nonce))
        if pkt is None:
            return None, None, None, None
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.bind(("0.0.0.0", 0))
            udp_punch.disable_udp_connreset(sock)
            UDP.tune_udp_socket(sock)
            deadline = time.monotonic() + max(0.2, float(timeout))
            next_send = 0.0
            while time.monotonic() < deadline:
                now = time.monotonic()
                if now >= next_send:
                    try:
                        sock.sendto(pkt, target)
                    except OSError:
                        break
                    next_send = now + 0.14
                wait = min(0.08, max(0.01, deadline - time.monotonic()))
                sock.settimeout(wait)
                try:
                    data, addr = sock.recvfrom(UDP.MAX_DATAGRAM_BYTES + 1)
                except socket.timeout:
                    continue
                except OSError:
                    break
                raw = UDP.decode_datagram(data)
                parsed = P.parse_udp_welcome(raw, expected_nonce=nonce)
                if parsed is not None:
                    assign_msg, kick = parsed
                    if kick is not None:
                        sock.close()
                        return None, None, None, kick
                    sock.setblocking(False)
                    return sock, addr, assign_msg, None
        except OSError:
            pass
        try:
            sock.close()
        except OSError:
            pass
        return None, None, None, None

    def _start_playing(self, host, port, reconnecting=False):
        class _ClientTx(object):
            def __init__(self, owner):
                self._owner = owner
            def _send(self, obj):
                return self._owner._send_reliable(obj)

        # If TCP fails on a non-relay address (e.g. host forwarded UDP only),
        # try joining straight over pure UDP with zero TCP socket.
        is_tcp_relay = any(
            str(host).lower().endswith(sfx)
            for sfx in (".run.pinggy-free.link", ".pinggy.link",
                        "bore.pub", ".tcp.ngrok.io", ".ngrok.io")
        )
        force_udp = (os.environ.get("ACA_MP_UDP_ONLY", "").strip() == "1")
        sock = None
        used = host
        direct_udp = None
        if force_udp and not is_tcp_relay:
            u_sock, u_addr, u_assign, u_kick = self._try_udp_direct_join(host, port)
            if u_kick is not None:
                self.mode = "panel"
                self.status = u_kick
                return False
            if u_sock is not None and u_assign is not None:
                direct_udp = (u_sock, u_addr, u_assign)
        if direct_udp is None:
            try:
                sock, used = self._connect_socket(host, port)
            except OSError as exc:
                if not is_tcp_relay:
                    u_sock, u_addr, u_assign, u_kick = self._try_udp_direct_join(
                        host, port, timeout=0.8)
                    if u_kick is not None:
                        self.mode = "panel"
                        self.status = u_kick
                        return False
                    if u_sock is not None and u_assign is not None:
                        direct_udp = (u_sock, u_addr, u_assign)
                        used = u_addr[0]
                if direct_udp is None:
                    self.mode = "reconnecting" if reconnecting else "panel"
                    if reconnecting:
                        self.status = "Rejoining... (%s)" % (
                            exc.strerror if getattr(exc, "strerror", None) else exc)
                    else:
                        self.status = "could not connect to %s:%d (%s)" % (
                            host, port,
                            exc.strerror if getattr(exc, "strerror", None) else exc)
                    return False
        if sock is not None:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            if getattr(self, "_udp_override", None) or str(host).endswith(".ply.gg"):
                # Free playit TCP tunnels only open for a game's own hello; the
                # host skips this as one malformed line.
                try:
                    sock.sendall(PLAYIT_PREAMBLE)
                except OSError:
                    pass
            sock.setblocking(False)
            self.sock = sock
            self.wire = Wire(sock)
            self._udp_only_client = False
        else:
            self.sock = None
            self.wire = None
            self._udp_only_client = True
        self.sess = MatchSession(_ClientTx(self), is_host=False, local_id=0)
        self.net_telemetry = NetworkTelemetry()
        self._net_warning = ""
        self.view = make_view(self.map_name)
        self._local_firing_prev = False
        self._remote_firing_prev = {}
        self._remote_shot_ev_seen = {}
        self._client_tick = 0.0
        self._latest_snap_tick = None
        self._latest_snap_rx = 0.0
        self._df_act_client = None
        # Predict our own movement from the very first frame. It seeds from
        # the first authoritative snapshot rather than a guessed origin, so
        # joining while standing in geometry is still impossible.
        self._pred = AR.Predictor(
            AR.build_move_walls(self.view.map_rows, self.map_name),
            PLAYER_SPEED, SPRINT_SPEED)
        self._killfeed = []
        self._match_state = {}
        # A client joins into a frozen lobby until a host room-state packet
        # says countdown or playing. It never locally assumes play started.
        self._session_phase = "lobby"
        self._countdown_left = 0.0
        self._room_state_last = 0.0
        self._intro_left = 0.0
        self._intro_armed = False
        if direct_udp is not None:
            u_sock, u_addr, u_assign = direct_udp
            self._peer_addr = (used, port)
            self.mode = "playing"
            self._reconnect_connecting = bool(reconnecting)
            self._last_recv = time.monotonic()
            self.udp_sock = u_sock
            self._udp_peer_addr = u_addr
            self._udp_token = P.assign_udp_token(u_assign)
            self._udp_active = True
            self._udp_started_at = self._last_recv
            self._udp_last_rx = self._last_recv
            self._udp_last_snapshot = self._last_recv
            self._client_rudp = RUDP.ReliableUdpChannel(self._udp_token)
            with self._client_rudp_lock:
                self._client_rudp_inbox.clear()
            with self.sess._buf_lock:
                self.sess._buf.interp_delay = 0.017
            self._client_udp_worker = UDP.UdpEndpointWorker(
                u_sock, self._handle_client_udp_datagram, name="mp-client-udp")
            self._apply_assign_message(u_assign, start_udp=False)
            self.status = "connected (UDP) to %s:%d" % (used, port)
            return True
        # Announce ourselves before anything else. The host holds every new
        # connection unverified until this arrives, which is what stops its
        # own lobby relay from being accepted as an opponent. The name rides
        # in the same packet: it is the same declaration, and a second
        # message would mean a peer could be seated nameless and have to
        # introduce itself later. So does the cosmetic loadout, for the same
        # reason -- nobody changes hats mid-round, and a peer that has to ask
        # twice is a peer that can be seated wearing nothing.
        self.wire._send(P.make_join_match(
            self.map_name, self.play_name(), profile_store.equipped(),
            token=getattr(self, "_join_token", None),
            resume=getattr(self, "_resume_token", None),
            version=self._mp_build[0], build=self._mp_build[1],
            machine=self._machine_tag))
        self.wire.flush()
        # Enter the live-match mode HERE. Without this the client stayed in
        # "panel", so update() never dispatched to _update_client and the
        # handshake never completed -- the join sat on "connecting..." until
        # the player gave up.
        self._peer_addr = (used, port)
        self.mode = "playing"
        self._reconnect_connecting = bool(reconnecting)
        self.status = ("Rejoining match..." if reconnecting else
                       "connecting to %s:%d..." % (used, port))
        # Arm the silence watchdog from the moment we are connected, so a
        # host that accepts us and then never speaks times out instead of
        # leaving us on "connecting..." forever.
        self._last_recv = time.monotonic()
        return True

    # ── per-frame ──

    def update(self, keys, mouse, dt):
        """Advance the match, or start a pending one. Called every frame
        while the multiplayer screen is up."""
        if self._pending:
            action, arg = self._pending.pop(0)
            if action == "host":
                try:
                    self._start_hosting(arg)
                except OSError as exc:
                    self.mode = "panel"
                    self.status = "could not host: %s" % (
                        exc.strerror if getattr(exc, "strerror", None) else exc,)
            else:
                _disc.close_shared_lan_scanner()
                self._lan_scanner = None
                self._owns_lan_scanner = False
                if action == "join_relay":
                    self._start_playing_relay(arg[0], arg[1])
                else:
                    self._start_playing(arg[0], arg[1])
        if self._toast_left > 0:
            self._toast_left -= dt
            if self._toast_left <= 0:
                self._toast = ""
        # Chat ages on every mode, and so does the respawn clock: both are
        # wall-clock, not sim-clock, so they keep running in the frozen lobby
        # and while paused -- a countdown that stopped when you opened the
        # menu would be a countdown you could cheat.
        self._age_chat()
        self._tick_respawn(dt)
        # Fallen bodies age on the frame clock, alongside the respawn countdown
        # that decides how long they stay on the floor.
        if self.view is not None:
            self.view.advance_corpses()
        # Advance joiner's smooth 60 FPS plant/defuse animation clock between
        # the host's 2 Hz match_state updates (prevents ~2 FPS animation stutter).
        if self.mode == "playing" and self.sim is None and self._df_act_client is not None:
            act = self._df_act_client
            lid = self.sess.local_id if self.sess is not None else 0
            still_now = self.paused or self._composing or self._buy_open or self.input_frozen()
            if act["pid"] == lid and (still_now or not keys[pygame.K_e] or lid in self._down_ids()):
                self._df_act_client = None
            else:
                dur = max(0.25, float(act["dur"]))
                act["u"] = min(0.995, act["u"] + max(0.0, float(dt)) / dur)
        # Intro/countdown clock. The host owns its full countdown; clients
        # count down locally between host corrections and remain frozen until
        # the explicit live phase arrives.
        if self.mode == "hosting" and self._session_phase == "countdown":
            self._countdown_left = max(0.0, self._countdown_left - dt)
            self._intro_left = self._countdown_left
        elif self._intro_left > 0.0:
            self._intro_left = max(0.0, self._intro_left - dt)
        if self._direct_3d() and self.mode in ("hosting", "playing"):
            still_3d = self.paused or self._composing or self.input_frozen()
            try:
                if pygame.display.get_init():
                    from core.config import get_mouse_pressed as _get_mouse_pressed
                    self._rmb_down = bool(_get_mouse_pressed()[2])
            except Exception:
                pass
            # Keep view._local_pos aligned with this tick's origin before springs/boom update.
            if self.sim is not None and 0 in self.sim.players:
                m_pos = self.sim.players[0]
                self.view._local_pos = (m_pos["x"], m_pos["y"])
            elif self.sim is None and self._pred is not None and self._pred.seeded:
                self.view._local_pos = (self._pred.x, self._pred.y)
            self.view.set_aiming(self._rmb_down and not still_3d)
            self.view.tick_3d(dt, still=still_3d)
        if self.mode == "hosting":
            self._tick_lan_broadcast()
            self._update_host(keys, mouse, dt)
        elif self.mode == "playing":
            self._update_client(keys, mouse, dt)
            if self.mode == "playing":
                self._update_network_warning()
        elif self.mode == "reconnecting":
            self._update_reconnect()
        self._push_hud_tables()
        self._sync_grab()

    def _direct_3d(self):
        return bool(self.view is not None and getattr(self.view, "direct_3d", False))

    def _sync_grab(self):
        """Hold SDL relative pointer grab only during live unpaused 3D play."""
        round_over = False
        if self.mode in ("hosting", "playing"):
            try:
                round_over = bool(self._round_result()[0])
            except Exception:
                round_over = False
        want = (
            self._direct_3d()
            and self.mode in ("hosting", "playing")
            and not self.paused
            and not self._composing
            and not self.input_frozen()
            and not self._buy_open
            and not self._scoreboard
            and not round_over
            and not self._focus_lost
        )
        if not want and self.view is not None and hasattr(self.view, "set_aiming"):
            self._rmb_down = False
            self.view.set_aiming(False)
        if want != self._grabbed:
            self._grabbed = want
            try:
                from mobile import is_android as _is_android
                if _is_android():
                    return
            except Exception:
                pass
            try:
                if pygame.display.get_init() and pygame.display.get_surface() is not None:
                    pygame.event.set_grab(bool(want))
                    pygame.mouse.get_rel()
            except Exception:
                pass

    def _push_hud_tables(self):
        """Hand the host's name, team and appearance tables to the view.

        Done once per frame in update(), NOT as a side effect of drawing.
        Names are needed by more than the renderer -- the pause card, the
        lobby roster and the round-over banner all read them -- and a value
        that only lands during draw() is invisible to every non-drawing
        caller, which is how a "who is this" lookup ends up answering with a
        slot label while the same name is drawn correctly one line away.

        Looks are pushed here for the same reason, and the need is sharper:
        the view repaints a cached sprite when its owner changes, and that
        repaint happens in the pose lookup rather than in a draw call.
        """
        if self.view is None:
            return
        st = self._match_state or {}
        self.view._names = st.get("names", {}) or {}
        self.view._teams = st.get("teams", {}) or {}
        # Who is awaiting respawn, so the view can keep their corpse on the
        # floor. Pushed from the dead set plus the locally-ticked countdown,
        # never from the entity state bit alone: that appears only in 2 Hz
        # packets, so a body keyed on it strobes between drawn and not-drawn
        # between updates -- and keyed on the countdown alone it missed every
        # death with no wait attached, which is how a client could be killed
        # twice in a row and watch the arena stay spotless both times.
        self.view._respawn_waiting = tuple(self._down_ids())
        # Whether this frame is an aiming frame. Pushed from the same authority
        # the cursor logic in app.py uses, so the combat reticle and the menu
        # arrow can never disagree about who owns the pointer: during the lobby
        # and the start countdown the arrow is live and the crosshair is not,
        # and in a round it is the reverse. The local entity is ALIVE in the
        # lobby -- the host seats and snapshots you before the sim runs -- so
        # without this the arena drew an aiming reticle over a MATCH LOBBY panel
        # that has nothing in it to aim at.
        _round_over = False
        try:
            _round_over = bool(self._round_result()[0])
        except Exception:
            _round_over = False
        self.view.postmatch_active = _round_over
        self.view.aim_frozen = self.input_frozen() or _round_over
        looks = dict(st.get("looks", {}) or {})
        # Seed our own slot from the local profile when the host said nothing
        # about it. A host predating cosmetics publishes no looks table at all
        # and would otherwise silently repaint us in default olive; and even a
        # current host only publishes what each peer CLAIMED, so this is the
        # one path where our own loadout is read from disk rather than from a
        # socket.
        mine = str(getattr(self.sess, "local_id", 0) if self.sess else 0)
        if mine not in looks:
            looks[mine] = profile_store.equipped()
        self.view._looks = looks

    def _check_tunnel_alive(self):
        """Detect a relay process that died mid-session and say so honestly.

        Remote players were connected through it, so they are cut off; the
        address on screen is dead. Fall back to the LAN code and tell the host
        to host again for a fresh address rather than leaving a stale invite.
        """
        proc = self._tunnel_proc
        if proc is None or proc.poll() is None:
            return
        with self._tunnel_lock:
            if self._tunnel_proc is proc:
                self._tunnel_proc = None
        tcp_tunnel.stop_process(proc)
        self._tunnel_active = False
        self.forwarded = False
        self._udp_public_ok = getattr(self, "udp_srv", None) is not None
        self.share_host = portmap.local_ip()
        if self.srv is not None:
            self.share_port = self.srv.getsockname()[1]
        self.room_code = roomcode.encode(self.share_host, self.share_port,
                                         prefix=self.code_prefix)
        self.forward_note = "public TCP tunnel lost (relay exited)"
        self.status = "internet tunnel lost - leave and host again for a new address"

    def _start_playing_relay(self, relay_cfg, short_body):
        """Resolve a short code via UDP relay, punch direct P2P, else relay UDP."""
        class _ClientTx(object):
            def __init__(self, owner):
                self._owner = owner
            def _send(self, obj):
                return self._owner._send_reliable(obj)

        relay_addr = udp_relay.resolve_relay_addr(relay_cfg)
        if relay_addr is None:
            self.mode = "panel"
            self.status = "could not reach relay server %s:%d" % relay_cfg
            return False
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.bind(("0.0.0.0", 0))
            udp_punch.disable_udp_connreset(sock)
            UDP.tune_udp_socket(sock)
            local_port = sock.getsockname()[1]
            lan_ip = udp_punch.clean_ipv4(portmap.local_ip())
            local_cands = [[lan_ip, local_port]] if lan_ip and lan_ip != "127.0.0.1" else []
            req = udp_relay.encode_control({
                "t": udp_relay.T_RJOIN,
                "code": short_body,
                "c": local_cands,
            })
            if req is None:
                sock.close()
                self.mode = "panel"
                self.status = "invalid room code"
                return False

            # Phase 1: ask the relay for host's reflexive address + route ID.
            match_msg = None
            deadline = time.monotonic() + 2.0
            next_send = 0.0
            while time.monotonic() < deadline:
                now = time.monotonic()
                if now >= next_send:
                    try:
                        sock.sendto(req, relay_addr)
                    except OSError:
                        break
                    next_send = now + 0.25
                sock.settimeout(min(0.08, max(0.01, deadline - time.monotonic())))
                try:
                    data, addr = sock.recvfrom(UDP.MAX_DATAGRAM_BYTES + 1)
                except socket.timeout:
                    continue
                except OSError:
                    break
                ctrl = udp_relay.decode_control(data)
                if ctrl is None or addr != relay_addr:
                    continue
                if ctrl.get("t") == udp_relay.T_RERR:
                    sock.close()
                    self.mode = "panel"
                    self.status = str(ctrl.get("msg") or "room code not found")
                    return False
                if ctrl.get("t") == udp_relay.T_RMATCH:
                    match_msg = ctrl
                    break
            if match_msg is None:
                sock.close()
                self.mode = "panel"
                self.status = "relay timed out looking up %s" % short_body
                return False

            rid = int(match_msg.get("rid") or 0) & 0xFFFFFFFF
            host_pub = (udp_relay.clean_candidate_list([match_msg.get("pub")])
                        if match_msg.get("pub") else [])
            host_cands = udp_relay.clean_candidate_list(match_msg.get("c"))
            targets = []
            for pair in host_pub + host_cands:
                if pair not in targets:
                    targets.append(pair)
            tok = P.clean_token(match_msg.get("k"))
            if tok:
                self._join_token = tok

            # Phase 2: try direct P2P UDP join first, then fall back to binary UDP relay.
            nonce = secrets.randbits(32)
            join_msg = P.make_join_match(
                self.map_name, self.play_name(), profile_store.equipped(),
                token=getattr(self, "_join_token", None),
                resume=getattr(self, "_resume_token", None),
                version=self._mp_build[0], build=self._mp_build[1],
                machine=self._machine_tag)
            join_pkt = UDP.encode_datagram(P.make_udp_join(join_msg, nonce))
            if join_pkt is None:
                sock.close()
                self.mode = "panel"
                self.status = "could not encode join packet"
                return False

            won_addr = None
            won_assign = None
            used_relay = False
            punch_start = time.monotonic()
            punch_end = punch_start + 2.2
            relay_after = punch_start + 0.55
            next_send = 0.0
            while time.monotonic() < punch_end:
                now = time.monotonic()
                if now >= next_send:
                    for tgt in targets:
                        try:
                            sock.sendto(join_pkt, tgt)
                        except OSError:
                            pass
                    if rid and now >= relay_after:
                        try:
                            sock.sendto(udp_relay.wrap_relay(rid, join_pkt), relay_addr)
                        except OSError:
                            pass
                    next_send = now + 0.14
                sock.settimeout(min(0.06, max(0.01, punch_end - time.monotonic())))
                try:
                    data, addr = sock.recvfrom(UDP.MAX_DATAGRAM_BYTES + 1)
                except socket.timeout:
                    continue
                except OSError:
                    break
                from_relay = False
                if udp_relay.is_relay_packet(data):
                    unwrapped = udp_relay.unwrap_relay(data)
                    if unwrapped is None or unwrapped[0] != rid:
                        continue
                    data = unwrapped[1]
                    from_relay = True
                raw = UDP.decode_datagram(data)
                parsed = P.parse_udp_welcome(raw, expected_nonce=nonce)
                if parsed is not None:
                    assign_msg, kick = parsed
                    if kick is not None:
                        sock.close()
                        self.mode = "panel"
                        self.status = kick
                        return False
                    won_assign = assign_msg
                    used_relay = from_relay
                    won_addr = udp_relay.relay_vaddr(rid) if from_relay else addr
                    break
            if won_assign is None:
                sock.close()
                self.mode = "panel"
                self.status = "host did not answer room %s" % short_body
                return False
            sock.setblocking(False)
        except OSError as exc:
            try:
                sock.close()
            except OSError:
                pass
            self.mode = "panel"
            self.status = "UDP join failed: %s" % exc
            return False

        self.sock = None
        self.wire = None
        self._udp_only_client = True
        self.sess = MatchSession(_ClientTx(self), is_host=False, local_id=0)
        self.net_telemetry = NetworkTelemetry()
        self._net_warning = ""
        self.view = make_view(self.map_name)
        self._local_firing_prev = False
        self._remote_firing_prev = {}
        self._remote_shot_ev_seen = {}
        self._client_tick = 0.0
        self._latest_snap_tick = None
        self._latest_snap_rx = 0.0
        self._df_act_client = None
        self._pred = AR.Predictor(
            AR.build_move_walls(self.view.map_rows, self.map_name),
            PLAYER_SPEED, SPRINT_SPEED)
        self._killfeed = []
        self._match_state = {}
        self._session_phase = "lobby"
        self._countdown_left = 0.0
        self._room_state_last = 0.0
        self._intro_left = 0.0
        self._intro_armed = False
        self._peer_addr = relay_addr if used_relay else won_addr
        self.mode = "playing"
        self._reconnect_connecting = False
        self._last_recv = time.monotonic()
        self.udp_sock = sock
        self._client_relay_addr = relay_addr if used_relay else None
        self._client_relay_rid = rid if used_relay else 0
        self._client_relay_shim = (
            udp_relay.RelaySendShim(sock, relay_addr, rid)
            if used_relay else None)
        self._udp_peer_addr = won_addr
        self._udp_token = P.assign_udp_token(won_assign)
        self._udp_active = True
        self._udp_started_at = self._last_recv
        self._udp_last_rx = self._last_recv
        self._udp_last_snapshot = self._last_recv
        self._client_rudp = RUDP.ReliableUdpChannel(self._udp_token)
        with self._client_rudp_lock:
            self._client_rudp_inbox.clear()
        with self.sess._buf_lock:
            self.sess._buf.interp_delay = 0.022 if used_relay else 0.017
        self._client_udp_worker = UDP.UdpEndpointWorker(
            sock, self._handle_client_udp_datagram, name="mp-client-udp")
        self._apply_assign_message(won_assign, start_udp=False)
        self.status = ("connected (UDP RELAY)" if used_relay
                       else "connected (P2P UDP DIRECT)")
        return True

    def _host_udp_send(self, udp_sock, packet, address):
        """Send a host UDP packet directly or through the active binary relay."""
        if packet is None or udp_sock is None or address is None:
            return
        if udp_relay.is_relay_vaddr(address):
            relay = getattr(self, "_udp_relay", None)
            if relay is None or relay.relay_addr is None:
                return
            try:
                udp_sock.sendto(udp_relay.wrap_relay(address[1], packet), relay.relay_addr)
            except OSError:
                pass
            return
        try:
            udp_sock.sendto(packet, address)
        except OSError:
            pass

    def _handle_host_udp_datagram(self, data, address):
        """Authenticate and ingest one client datagram (worker or pump)."""
        now = time.monotonic()
        udp_sock = getattr(self, "udp_srv", None)
        if udp_sock is None:
            return
        if udp_relay.is_relay_packet(data):
            unwrapped = udp_relay.unwrap_relay(data)
            if unwrapped is not None:
                rid, inner = unwrapped
                if rid in self._relay_routes:
                    self._handle_host_udp_datagram(inner, udp_relay.relay_vaddr(rid))
            return
        relay = getattr(self, "_udp_relay", None)
        if relay is not None and udp_relay.is_relay_control_packet(data):
            ctrl = udp_relay.decode_control(data)
            if ctrl is not None and relay.handle_control(ctrl, address):
                if relay.registered and not self._relay_code_active:
                    self.room_code = relay.full_code
                    self._relay_code_active = True
                    self.forwarded = True
                    self._udp_public_ok = True
                    if relay.public_addr:
                        self.share_host = relay.public_addr[0]
                        self.share_port = relay.public_addr[1]
                    self.forward_note = "UDP relay room ready (%s)." % relay.full_code
                    self._network_check_pending = False
                for rid, targets in relay.pop_peers():
                    self._relay_routes[rid] = targets
                    punch_pkt = UDP.encode_datagram(
                        P.make_udp_ack("", 0, self.sim.tick if self.sim is not None else 0))
                    if punch_pkt is not None:
                        for tgt in targets:
                            try:
                                udp_sock.sendto(punch_pkt, tgt)
                            except OSError:
                                pass
                return
        if udp_punch.is_stun_packet(data):
            if (self._udp_puncher is not None
                    and self._udp_puncher.handle_packet(data, address, now)):
                for peer in list(self.peers):
                    if not peer.udp_ready:
                        self._send_host_udp_candidates(peer)
            return
        raw = UDP.decode_datagram(data)
        if raw is None:
            return
        ujoin = P.parse_udp_join(raw)
        if ujoin is not None:
            join_raw, jnonce = ujoin
            with self._udp_lock:
                self._udp_join_queue.append((address, join_raw, jnonce))
            return
        hello = P.parse_udp_hello(raw)
        if hello is not None:
            token, nonce = hello
            with self._udp_lock:
                peer = self._udp_peers_by_token.get(token)
                if (peer is None or peer not in self.peers or
                        not UDP.token_matches(token, peer.udp_token)):
                    return
                if now - peer.udp_last_probe < 0.04:
                    return
                peer.udp_last_probe = now
                peer.udp_nonce = nonce
                peer.udp_last_seen = now
                if now >= peer.udp_retry_after:
                    peer.udp_addr = address
                    peer.udp_ready = True
                    if peer.rudp is None and peer.udp_token:
                        peer.rudp = RUDP.ReliableUdpChannel(peer.udp_token)
            ack = P.make_udp_ack(token, nonce,
                                 self.sim.tick if self.sim is not None else 0)
            packet = UDP.encode_datagram(ack) if ack else None
            self._host_udp_send(udp_sock, packet, address)
            return
        token = P.clean_token(raw.get("u"))
        with self._udp_lock:
            peer = self._udp_peers_by_token.get(token)
            if (peer is None or peer not in self.peers or not peer.udp_ready
                    or peer.udp_addr != address
                    or not UDP.token_matches(token, peer.udp_token)):
                return
            peer_id = peer.player_id
            peer_token = peer.udp_token
            if RUDP.is_rudp_packet(raw):
                peer.udp_last_seen = now
                peer.last_seen = now
                rudp_ch = peer.rudp
            else:
                rudp_ch = None
            ping = None if rudp_ch is not None else P.parse_ping(raw)
            if rudp_ch is not None:
                pass
            elif ping is not None:
                peer.udp_last_seen = now
                peer.last_seen = now
                should_pong = (now - peer.udp_last_ping_at >= 0.05)
                if should_pong:
                    peer.udp_last_ping_at = now
                else:
                    ping = None
            else:
                if raw.get("t") != P.T_INPUT or self._session_phase not in ("playing", "warmup"):
                    return
                parsed = P.parse_input(raw)
                if parsed is None:
                    return
                budget = min(UDP.INPUT_BURST, peer.udp_input_budget
                             + (now - peer.udp_last_input) * UDP.MAX_INPUTS_PER_SECOND)
                peer.udp_last_input = now
                if budget < 1.0:
                    peer.udp_input_budget = budget
                    return
                peer.udp_input_budget = budget - 1.0
                peer.udp_last_seen = now
                peer.last_seen = now
        if rudp_ch is not None:
            tx_sock = (peer.udp_sock
                       if udp_relay.is_relay_vaddr(address) and peer.udp_sock is not None
                       else udp_sock)
            delivered = rudp_ch.on_packet(raw, tx_sock, address, now)
            if delivered:
                with peer._rudp_lock:
                    for obj in delivered:
                        peer.rudp_inbox.append(obj)
            return
        if ping is not None:
            pong = P.make_pong(ping)
            pong["u"] = peer_token
            packet = UDP.encode_datagram(pong)
            self._host_udp_send(udp_sock, packet, address)
            return
        self.sess._accept_input(raw, peer_id=peer_id)

    def _pump_udp_host(self):
        """Read bounded, authenticated client datagrams without blocking."""
        udp_sock = getattr(self, "udp_srv", None)
        if udp_sock is None:
            return
        now = time.monotonic()
        if self._udp_puncher is not None:
            self._udp_puncher.pump(now)
        relay = getattr(self, "_udp_relay", None)
        if relay is not None:
            cands = self._udp_puncher.candidates() if self._udp_puncher else ()
            relay.pump(candidates=cands, now=now)
        for peer in list(self.peers):
            if (peer.udp_ready and peer.rudp is not None
                    and peer.udp_addr is not None):
                peer.rudp.pump_retransmit(peer.udp_sock or udp_sock, peer.udp_addr, now)
        worker = getattr(self, "_host_udp_worker", None)
        if worker is not None:
            worker.drain_once()
            return
        for _ in range(UDP.MAX_DATAGRAMS_PER_PUMP):
            try:
                data, address = udp_sock.recvfrom(UDP.MAX_DATAGRAM_BYTES + 1)
            except (BlockingIOError, InterruptedError):
                break
            except ConnectionResetError:
                continue
            except OSError:
                break
            self._handle_host_udp_datagram(data, address)

    def _accept_udp_join(self, address, raw, nonce):
        """Seat a pure-UDP joiner directly on udp_srv (zero TCP socket)."""
        udp_sock = getattr(self, "udp_srv", None)
        if udp_sock is None or self.sim is None or self.sess is None:
            return False
        now = time.monotonic()
        # Prune stale join-nonce cache entries (idempotent UDP join retries).
        for key in list(self._udp_join_seen):
            if now - self._udp_join_seen[key][0] > 8.0:
                self._udp_join_seen.pop(key, None)
        cache_key = (address, nonce)
        cached = self._udp_join_seen.get(cache_key)
        if cached is not None:
            self._host_udp_send(udp_sock, cached[1], address)
            return True

        def _send_welcome(pkt_dict):
            encoded = UDP.encode_datagram(pkt_dict) if pkt_dict else None
            if encoded is not None:
                self._udp_join_seen[cache_key] = (now, encoded)
                self._host_udp_send(udp_sock, encoded, address)

        if not P.is_join_match(raw):
            return False
        want = getattr(self, "join_token", "")
        if want and not hmac.compare_digest(
                P.join_match_token(raw).encode("ascii", "replace"),
                want.encode("ascii", "replace")):
            return False
        if not os.environ.get("ACA_MP_ALLOW_SKEW"):
            cver, cbuild = P.join_match_version(raw), P.join_match_build(raw)
            if cver and (cver, cbuild) != self._mp_build:
                mine = ("v%s b%s" % self._mp_build
                        if self._mp_build[1] else "v%s" % self._mp_build[0])
                theirs = "v%s b%s" % (cver, cbuild) if cbuild else "v%s" % cver
                _send_welcome(P.make_udp_welcome(
                    nonce, kick_reason="VERSION MISMATCH: HOST %s YOU %s" % (mine, theirs)))
                return False
        if not _allow_self_join():
            peer_machine = P.join_match_machine(raw)
            if (not peer_machine or hmac.compare_digest(
                    peer_machine.encode("ascii", "replace"),
                    self._machine_tag.encode("ascii", "replace"))):
                _send_welcome(P.make_udp_welcome(
                    nonce, kick_reason="CANNOT JOIN A MATCH HOSTED ON THIS PC"))
                return False
        resume_token = P.join_match_resume(raw)
        if resume_token:
            for old_p in list(self.peers):
                if (old_p.resume_token and hmac.compare_digest(
                        old_p.resume_token.encode("ascii", "replace"),
                        resume_token.encode("ascii", "replace"))):
                    self._drop_peer(old_p, reserve=True)
                    break
        reservation = self._reconnect_reservations.get(resume_token)
        pid = None
        resumed_state = None
        if reservation is not None and reservation["expires_at"] > now:
            pid = reservation["player_id"]
            resumed_state = self.sim.resume_player(pid)
            self._reconnect_reservations.pop(resume_token, None)
            if resumed_state is None:
                pid = None
        used = set(p.player_id for p in self.peers)
        used.update(entry["player_id"]
                    for entry in self._reconnect_reservations.values())
        if pid is None:
            free = [i for i in range(1, self.players) if i not in used]
            if not free:
                _send_welcome(P.make_udp_welcome(nonce, kick_reason="MATCH IS FULL"))
                return False
            pid = free[0]
        peer = Peer(None, address, player_id=pid)
        peer.resume_token = secrets.token_hex(16).upper()
        if resumed_state is not None:
            nick = resumed_state.get("nick") or P.default_name(pid)
        else:
            nick = P.join_match_name(raw) or P.default_name(pid)
            self.sim.add_player(pid, nick, P.join_match_appearance(raw))
        peer.name = nick
        with self._udp_lock:
            peer.udp_token = secrets.token_hex(16).upper()
            relay = getattr(self, "_udp_relay", None)
            if (udp_relay.is_relay_vaddr(address)
                    and relay is not None and relay.relay_addr is not None):
                peer.udp_sock = udp_relay.RelaySendShim(
                    udp_sock, relay.relay_addr, address[1])
            else:
                peer.udp_sock = udp_sock
            peer.udp_addr = address
            peer.udp_ready = True
            peer.udp_last_seen = now
            peer.last_seen = now
            peer.rudp = RUDP.ReliableUdpChannel(peer.udp_token)
            self._udp_peers_by_token[peer.udp_token] = peer
        assign_msg = P.make_assign(
            pid, self.map_name, self.mode_name, peer.resume_token,
            resumed=resumed_state is not None,
            udp_token=peer.udp_token)
        _send_welcome(P.make_udp_welcome(nonce, assign_msg=assign_msg))
        self.peers.append(peer)
        self.sess.world = self.sim.snapshot_entities()
        self.sess.broadcast()
        self._publish_room_state(force=True)
        return True

    def _handle_peer_message(self, peer, raw):
        """Dispatch one verified client message (from either Direct RUDP or TCP)."""
        ping = P.parse_ping(raw)
        if ping is not None:
            now_ping = time.monotonic()
            if now_ping - peer.last_ping_at >= 0.25:
                peer.last_ping_at = now_ping
                peer.send_reliable(P.make_pong(ping))
            return
        fallback = P.parse_udp_fallback(raw)
        if fallback is not None:
            token, _nonce = fallback
            if UDP.token_matches(token, peer.udp_token) and not peer.udp_only:
                peer.udp_ready = False
                peer.udp_addr = None
                peer.udp_retry_after = time.monotonic() + UDP.UDP_FALLBACK_RETRY
            return
        cands = P.parse_udp_candidates(raw)
        if cands is not None:
            now_c = time.monotonic()
            with self._udp_lock:
                peer.udp_candidates = udp_punch.merge_candidates(
                    peer.udp_candidates, cands)
                if not peer.udp_ready:
                    peer.udp_punch_until = max(
                        peer.udp_punch_until, now_c + 10.0)
                    peer.udp_next_punch = 0.0
            self._send_host_udp_candidates(peer)
            return
        if P.parse_match_leave(raw):
            self._drop_peer(peer)
            return
        body = P.parse_match_chat(raw)
        if body is not None:
            self._relay_match_chat(peer, body)
            return
        pick = P.parse_team_pick(raw)
        if pick is not None:
            self._apply_team_pick(peer.player_id, pick)
            return
        vote = P.parse_map_vote(raw)
        if vote is not None:
            self._apply_map_vote(peer.player_id, vote)
            return
        cmd = P.parse_lobby_cmd(raw)
        if cmd is not None:
            self._apply_lobby_cmd(peer.player_id, cmd)
            return
        buy_id = P.parse_buy(raw)
        if buy_id is not None:
            if self._session_phase in ("playing", "warmup") and self.sim is not None:
                ok, _note = self.sim.buy_item(peer.player_id, buy_id)
                if ok:
                    self.sess.world = self.sim.snapshot_entities()
                    self.sess.broadcast()
                    self._publish_room_state(force=True)
            return
        if P.parse_action(raw) is not None:
            if self._session_phase in ("playing", "warmup"):
                self.sess._accept_action(raw, peer_id=peer.player_id)
            return
        if self._session_phase in ("playing", "warmup"):
            sk, sa = raw.get("sk"), raw.get("sa")
            if (peer.wire is not None
                    and isinstance(sk, int) and isinstance(sa, int)
                    and 0 <= sa <= 1000):
                lag = (self.sess.tick - sk) & 0xFFFFFFFF
                rtt = lag * 1000.0 / TICK_RATE - sa
                if lag < 0x80000000 and rtt >= 0.0:
                    peer.wire.pace_sample(rtt)
            self.sess._accept_input(raw, peer_id=peer.player_id)

    def _update_host(self, keys, mouse, dt):
        srv = self.srv
        if srv is None:
            return
        # Drain reliable control messages incrementally so partial nonblocking
        # writes cannot lose framing or let a slow peer block this sim loop.
        for peer in list(self.peers):
            if peer.wire is not None:
                peer.wire.flush()
        self._check_tunnel_alive()
        # Process any pure-UDP direct join requests queued by UdpEndpointWorker.
        pending_uj = []
        with self._udp_lock:
            while self._udp_join_queue:
                pending_uj.append(self._udp_join_queue.popleft())
        for u_addr, u_raw, u_nonce in pending_uj:
            self._accept_udp_join(u_addr, u_raw, u_nonce)
        # ── accept ──
        # An accepted socket is only a CANDIDATE. It gets a roster slot when
        # its join handshake arrives, so the lobby relay (which connects to
        # 127.0.0.1 on a fixed port and never speaks the match protocol)
        # cannot become a phantom opponent.
        # Pending sockets never reserve a player slot (slots are only taken at
        # promotion), so a scanner cannot lock out real players. They are
        # capped, and the oldest is evicted when the cap is hit.
        for _ in range(ACCEPTS_PER_FRAME):
            try:
                conn, addr = srv.accept()
            except (BlockingIOError, OSError):
                break
            try:
                conn.setblocking(False)
                conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except OSError:
                try:
                    conn.close()
                except OSError:
                    pass
                continue
            while len(self._pending_peers) >= MAX_PENDING_PEERS:
                self._drop_peer(self._pending_peers[0])
            self._pending_peers.append(Peer(conn, addr))
        # ── read every candidate and every player ──
        # Drop sockets that are already dead before selecting. A closed fd
        # makes select() fail for the whole batch, so one bad peer would
        # otherwise stall input from everyone else.
        now = time.monotonic()
        for peer in list(self._pending_peers) + list(self.peers):
            if peer.sock is None:
                continue
            try:
                if peer.sock.fileno() < 0:
                    if peer.verified and peer.udp_ready and (now - peer.udp_last_seen) < PEER_SILENCE_TIMEOUT:
                        peer.close_tcp()
                    else:
                        self._drop_peer(peer, reserve=peer.verified)
            except (OSError, ValueError):
                if peer.verified and peer.udp_ready and (now - peer.udp_last_seen) < PEER_SILENCE_TIMEOUT:
                    peer.close_tcp()
                else:
                    self._drop_peer(peer, reserve=peer.verified)
        # A candidate that never says anything is a stray connection, not a
        # slow player: a real client sends its handshake the moment connect()
        # returns. Without this the slot would be held forever.
        self._expire_reconnect_reservations(now)
        for peer in list(self.peers):
            if now - getattr(peer, "last_seen", now) > PEER_SILENCE_TIMEOUT:
                self._drop_peer(peer, reserve=True)
        for peer in list(self._pending_peers):
            if getattr(peer, "deferred", None) is not None and \
                    peer in self._pending_peers:
                if self._promote_pending_peer(peer, peer.deferred):
                    continue
            if now - peer.created > PENDING_PEER_TIMEOUT:
                self._drop_peer(peer)
        watch = [p for p in (self._pending_peers + self.peers) if p.sock is not None]
        if watch:
            try:
                ready, _, _ = select.select([p.sock for p in watch], [], [], 0)
            except (OSError, ValueError):
                ready = []
            for sock in ready:
                peer = next((p for p in watch if p.sock is sock), None)
                if peer is None:
                    continue
                try:
                    chunk = sock.recv(65536)
                except (BlockingIOError, InterruptedError):
                    continue
                except OSError:
                    # If direct P2P UDP is live, survive bootstrap TCP drop!
                    if (peer.verified and peer.udp_ready
                            and (time.monotonic() - peer.udp_last_seen) < PEER_SILENCE_TIMEOUT):
                        peer.close_tcp()
                    else:
                        self._drop_peer(peer, reserve=peer.verified)
                    continue
                if chunk == b"":
                    if (peer.verified and peer.udp_ready
                            and (time.monotonic() - peer.udp_last_seen) < PEER_SILENCE_TIMEOUT):
                        peer.close_tcp()
                    else:
                        self._drop_peer(peer, reserve=peer.verified)
                    continue
                peer.last_seen = time.monotonic()
                peer.buf += chunk
                if len(peer.buf) > 1 << 20:
                    # A peer streaming without newlines must not eat RAM.
                    self._drop_peer(peer)
                    continue
                while b"\n" in peer.buf:
                    line, peer.buf = peer.buf.split(b"\n", 1)
                    if not line.strip():
                        continue
                    raw = P.decode(line)
                    if not isinstance(raw, dict):
                        continue
                    if not peer.verified:
                        if not self._promote_pending_peer(peer, raw):
                            break
                        continue
                    self._handle_peer_message(peer, raw)
                    if peer not in self.peers:
                        break
        self._pump_udp_host()
        # Drain any Reliable-UDP control messages received on direct P2P UDP.
        for peer in list(self.peers):
            msgs = []
            with peer._rudp_lock:
                while peer.rudp_inbox:
                    msgs.append(peer.rudp_inbox.popleft())
            for raw in msgs:
                if peer not in self.peers:
                    break
                self._handle_peer_message(peer, raw)
        # Keep punching candidate pinholes for peers still on TCP fallback.
        udp_srv = getattr(self, "udp_srv", None)
        if udp_srv is not None and self.peers:
            now_p = time.monotonic()
            for peer in list(self.peers):
                if peer.udp_ready or not peer.udp_token:
                    continue
                self._send_host_udp_candidates(peer)
                if (peer.udp_candidates and now_p < peer.udp_punch_until
                        and now_p >= peer.udp_next_punch):
                    tick_now = self.sim.tick if self.sim is not None else 0
                    pkt = UDP.encode_datagram(
                        P.make_udp_ack(peer.udp_token, 0, tick_now))
                    if pkt is not None:
                        for addr in peer.udp_candidates:
                            try:
                                udp_srv.sendto(pkt, addr)
                            except OSError:
                                pass
                    burst = (peer.udp_punch_until - now_p) > 8.0
                    peer.udp_next_punch = now_p + (0.08 if burst else 0.25)
        # The lobby is a real pre-game state, not an auto-start wait: accepted
        # players and their roster remain visible, but the simulation does not
        # consume input or advance until the host presses START MATCH.
        if self._session_phase == "lobby":
            self._publish_room_state()
            self._acc = 0.0
            return
        if self._session_phase == "countdown":
            remaining = self._countdown_left
            self._intro_left = remaining
            self._publish_room_state()
            if remaining > 0.0:
                self._acc = 0.0
                return
            # GO: publish the authoritative live phase before accepting any
            # movement/fire input. Clients stay frozen until this arrives.
            self._session_phase = "playing"
            self._match_started = True
            self._countdown_left = 0.0
            self._intro_left = 0.0
            self._acc = 0.0
            if self.sim is not None and self.sim.defusal is not None:
                self.sim.start_defusal_match()
            self._publish_room_state(force=True)
        if self._session_phase not in ("playing", "warmup"):
            self._acc = 0.0
            return
        # ── the host's own input, through the same path as everyone ──
        me = self.sim.players.get(0)
        if me is not None:
            # Paused: keep the match and the sockets alive, but stand still
            # and hold fire so the local player is not acting from a menu.
            # Typing counts as being in a menu: a player who opened chat must
            # not walk into a crosshair because they pressed W.
            still = self.paused or self._composing or self._buy_open or self.input_frozen()
            d3 = self._direct_3d()
            ax, ay = (0, 0) if still else local_axes(keys)
            firing = bool(mouse[2]) and not still
            sprinting = bool(keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]) \
                and not still
            buttons = 0
            if firing:
                buttons |= P.F_FIRING
            if sprinting:
                buttons |= P.F_SPRINTING
            if not still and keys[pygame.K_r]:
                buttons |= P.F_RELOAD
            if not still and keys[pygame.K_e]:
                buttons |= P.F_INTERACT
            if d3:
                buttons |= P.F_LOCAL_MOVE
                if self.view.is_ads() and not still:
                    buttons |= P.F_ADS
                if firing:
                    world_map = {e[0]: e for e in self.sess.world}
                    aim_a, aim_p = self.view.converged_aim(
                        (me["x"], me["y"]), world=world_map, local_id=0)
                else:
                    aim_a = self.view.look_sim_angle()
                    aim_p = self.view.effective_pitch()
            else:
                aim_a = self.view.aim_angle(mouse, (me["x"], me["y"]))
                aim_p = None
            inp = {"t": P.T_INPUT, "q": self.sim.tick, "mx": ax, "my": ay,
                   "a": aim_a,
                   "b": buttons}
            if aim_p is not None:
                inp["p"] = aim_p
            if self._want_weapon is not None:
                inp["w"] = self._want_weapon
            if self._want_cycle:
                # "c" survives parse_input as "wcycle", which is what the
                # simulation reads. Without it the host never sees the
                # request at all and Q silently does nothing.
                inp["c"] = 1
            if self._want_drop:
                inp["dr"] = 1
            if self._want_pickup:
                inp["pu"] = 1
            if getattr(self, "_want_throw", 0):
                inp["th"] = self._want_throw
            if self._want_melee:
                inp["me"] = 1
            self._want_weapon = None
            self._want_cycle = False
            self._want_drop = False
            self._want_pickup = False
            self._want_throw = 0
            self._want_melee = False
            self.sess._accept_input(inp, peer_id=0)
        # ── simulate ──
        acc = getattr(self, "_acc", 0.0) + min(dt, 0.1)
        steps = 0
        while acc + 1e-6 >= STEP and steps < 5:
            if getattr(self, "_bot_dir", None) is not None and getattr(self, "_bot_count", 0) > 0:
                self._bot_dir.step()
            self.sim.step()
            dirty_state = getattr(self.sim, "_state_dirty", False)
            # last_shot carries the shooter's id so only OUR gunfire kicks
            # the local camera. Firing on a remote player's shot would shake
            # the screen at the wrong moments and feel like input lag.
            shots = getattr(self.sim, "shots", [self.sim.last_shot] if self.sim.last_shot else [])
            shots_3d = getattr(self.sim, "shots_3d", ())
            for idx, shot in enumerate(shots):
                s3 = shots_3d[idx] if idx < len(shots_3d) else None
                end3 = s3[8] if s3 is not None else None
                pends3 = s3[9] if s3 is not None else ()
                if shot[4] == 0:
                    # The host owns the gun table too, so read the shooter's
                    # weapon straight from the sim: the rifle must kick like
                    # the rifle, not like the pistol it used to default to.
                    shooter = self.sim.players.get(0) or {}
                    if self._direct_3d():
                        self.view.on_local_shot(
                            shot[0], shot[1], shot[2], shot[3],
                            shot[5], shooter.get("weapon"),
                            end3=end3, pellet_ends3=pends3)
                    else:
                        self.view.on_local_shot(shot[0], shot[1], shot[2], shot[3],
                                                shot[5], shooter.get("weapon"))
                else:
                    shooter = self.sim.players.get(shot[4]) or {}
                    if self._direct_3d():
                        if s3 is not None and hasattr(self.view, "set_remote_pitch"):
                            self.view.set_remote_pitch(shot[4], s3[3])
                        self.view.on_remote_shot(
                            shot[4], shot[0], shot[1], shot[2],
                            shot[3], shot[5], end3=end3, pellet_ends3=pends3,
                            weapon=shooter.get("weapon"))
                    else:
                        self.view.on_remote_shot(shot[4], shot[0], shot[1], shot[2],
                                                 shot[3], shot[5])
            # The host is authoritative, so it plays its own events locally
            # exactly as a client would -- one code path, so the host and a
            # joiner see the same feedback for the same fight.
            self._play_events()
            if dirty_state:
                self._publish_room_state(force=True)
            acc = max(0.0, acc - STEP)
            steps += 1
        self._acc = acc
        # Parked intermission expiry (host-owned): resolve the map vote /
        # rematch / lobby transition now instead of the sim having already
        # restarted the old map under the dossier.
        self._resolve_intermission_expiry()
        # Match rules the client cannot infer from entity positions: scores,
        # teams, the round clock and which pickups are still on the map.
        if self.sim is not None:
            st = self.sim.match_state()
            st["scoreboard"] = self.sim.scoreboard()
            # Seed the countdown from the host's own tables before adopting
            # them, exactly as a client does with the packet it receives.
            # Without this the host only ever counted down its OWN deaths --
            # _respawn is otherwise written solely by the EV_KILL branch for
            # local_id -- so every remote corpse vanished on the machine that
            # owns the sim, and the one screen where you watch a whole fight go
            # down had bodies on it for nobody but you.
            # Seed the countdown from the host's own tables before adopting
            # them, exactly as a client does with the packet it receives.
            # Without this the host only ever counted down its OWN deaths --
            # _respawn is otherwise written solely by the EV_KILL branch for
            # local_id -- so every remote corpse vanished on the machine that
            # owns the sim, and the one screen where you watch a whole fight go
            # down had bodies on it for nobody but you.
            self._sync_respawn(st)
            self._match_state = st
            # ...and publish it. Until now the host sent the rules packet once,
            # at GO, and never again during a round -- so every client's
            # scoreboard, clock and team totals froze at zero for the whole
            # match. The pause standings table and the HUD score strip were
            # equally stale on a joiner; the hold-Tab board just made it obvious
            # enough to chase. Same cadence as the lobby's, which already had it.
            self._publish_room_state()
        self._advance_killfeed()
        self.view.update_feel()
        # Flush freshly produced snapshots, events, and room state this frame.
        for peer in list(self.peers):
            if peer.wire is not None:
                peer.wire.flush()

    def _expire_reconnect_reservations(self, now=None):
        """Release saved player state after its reconnect grace expires."""
        if now is None:
            now = time.monotonic()
        for token, entry in list(self._reconnect_reservations.items()):
            if now < entry["expires_at"]:
                continue
            self._reconnect_reservations.pop(token, None)
            if self.sim is not None:
                self.sim.expire_suspended_player(entry["player_id"])

    def _promote_pending_peer(self, peer, raw):
        """Turn a candidate connection into a roster player, or drop it.

        The ONLY thing that earns a slot is a join handshake. Everything
        else that can reach the port - the lobby relay's hello/query, a
        browser pre-connect, a port scan - is closed immediately, so no
        phantom opponent can appear and the round cannot start on its own.
        """
        if not P.is_join_match(raw):
            self._drop_peer(peer)
            return False
        # Secret-token handshake: reject before any slot is touched.
        want = getattr(self, "join_token", "")
        if want and not hmac.compare_digest(
                P.join_match_token(raw).encode("ascii", "replace"),
                want.encode("ascii", "replace")):
            self._drop_peer(peer)
            return False
        # Version gate. A stale client in a newer host (or the reverse) still
        # parses on the wire -- then the two sims disagree about weapons,
        # geometry or rules and the match desyncs with no error anywhere.
        # The join packet states the sender's build; a stated mismatch is
        # refused with a reason the joiner can act on, BEFORE any slot is
        # touched. Absence is tolerated, same rule as the appearance key, so
        # in-mission probes and pre-field handshakes still join. Set
        # ACA_MP_ALLOW_SKEW=1 to seat mixed builds anyway (dev only).
        if not os.environ.get("ACA_MP_ALLOW_SKEW"):
            cver, cbuild = P.join_match_version(raw), P.join_match_build(raw)
            if cver and (cver, cbuild) != self._mp_build:
                mine = "v%s b%s" % self._mp_build if self._mp_build[1] else "v%s" % self._mp_build[0]
                theirs = "v%s b%s" % (cver, cbuild) if cbuild else "v%s" % cver
                peer.wire._send(P.make_kick(
                    "VERSION MISMATCH: HOST %s YOU %s" % (mine, theirs)))
                self._drop_peer(peer, graceful=True)
                return False
        if not _allow_self_join():
            peer_machine = P.join_match_machine(raw)
            if (not peer_machine or hmac.compare_digest(
                    peer_machine.encode("ascii", "replace"),
                    self._machine_tag.encode("ascii", "replace"))):
                peer.wire._send(P.make_kick(
                    "CANNOT JOIN A MATCH HOSTED ON THIS PC"))
                self._drop_peer(peer, graceful=True)
                return False
        # A valid personal resume token reclaims the exact suspended slot.
        # The token is single-use: a fresh one is minted in the assignment
        # below, so an old connection cannot race the returning player.
        resume_token = P.join_match_resume(raw)
        if resume_token:
            for old_p in list(self.peers):
                if (old_p.resume_token and hmac.compare_digest(
                        old_p.resume_token.encode("ascii", "replace"),
                        resume_token.encode("ascii", "replace"))):
                    self._drop_peer(old_p, reserve=True)
                    break
        reservation = self._reconnect_reservations.get(resume_token)
        pid = None
        resumed_state = None
        if reservation is not None and reservation["expires_at"] > time.monotonic():
            pid = reservation["player_id"]
            resumed_state = self.sim.resume_player(pid)
            self._reconnect_reservations.pop(resume_token, None)
            if resumed_state is None:
                pid = None
        used = set(p.player_id for p in self.peers)
        used.update(entry["player_id"]
                    for entry in self._reconnect_reservations.values())
        if pid is None:
            free = [i for i in range(1, self.players) if i not in used]
            if not free:
                # Authenticated but full: park the handshake and retry each
                # frame. A resumed player bypasses this path and can always
                # reclaim their reserved slot.
                if peer in self._pending_peers:
                    peer.deferred = raw
                else:
                    self._drop_peer(peer)
                return False
            pid = free[0]
        peer.deferred = None
        peer.player_id = pid
        peer.resume_token = secrets.token_hex(16).upper()
        if peer in self._pending_peers:
            self._pending_peers.remove(peer)
        if resumed_state is not None:
            # Keep the old name, equipment, health, position, team and rules
            # score; the resume token proves this is the same returning seat.
            nick = resumed_state.get("nick") or P.default_name(pid)
        else:
            # Sanitize new identities at the host, never trust the client-side
            # name helper at the point where the text enters the roster.
            nick = P.join_match_name(raw) or P.default_name(pid)
            self.sim.add_player(pid, nick, P.join_match_appearance(raw))
        peer.name = nick
        # A private datagram secret authenticates this player's UDP input and
        # snapshots. TCP tunnels simply never complete this probe and retain
        # the reliable fallback without any special client configuration.
        with self._udp_lock:
            peer.udp_token = (secrets.token_hex(16).upper()
                              if getattr(self, "udp_srv", None) is not None else "")
            peer.udp_sock = getattr(self, "udp_srv", None)
            if peer.udp_token:
                peer.rudp = RUDP.ReliableUdpChannel(peer.udp_token)
                self._udp_peers_by_token[peer.udp_token] = peer
        if self._udp_puncher is not None:
            self._udp_puncher.refresh()
        # Every seat receives fresh private resume and UDP secrets.
        peer.wire._send(P.make_assign(
            pid, self.map_name, self.mode_name, peer.resume_token,
            resumed=resumed_state is not None,
            udp_token=peer.udp_token))
        self._send_host_udp_candidates(peer)
        peer.wire.flush()
        self.peers.append(peer)
        # Joining updates the frozen room roster; it does NOT start the game.
        # Seed one static snapshot so the client can render the arena behind
        # its lobby immediately, then publish the roster/room phase now.
        self.sess.world = self.sim.snapshot_entities()
        self.sess.broadcast()
        self._publish_room_state(force=True)
        return True

    def _drop_peer(self, peer, graceful=False, reserve=False):
        """Drop a connection, optionally holding its seat briefly for rejoin.

        ``graceful`` flushes queued output and half-closes before the close,
        so a last packet the peer needs to read actually arrives. Only worth
        it when something was just said to the peer.
        """
        if peer in self._pending_peers:
            self._pending_peers.remove(peer)
        if peer in self.peers:
            with self._udp_lock:
                if peer.udp_token:
                    self._udp_peers_by_token.pop(peer.udp_token, None)
                peer.udp_ready = False
                peer.udp_addr = None
            if peer.player_id is not None:
                suspended = None
                if reserve and peer.resume_token and self.sim is not None:
                    suspended = self.sim.suspend_player(peer.player_id)
                    if suspended is not None:
                        self._reconnect_reservations[peer.resume_token] = {
                            "player_id": peer.player_id,
                            "expires_at": (time.monotonic()
                                            + RECONNECT_RESERVATION_SECONDS),
                        }
                if suspended is None and self.sim is not None:
                    self.sim.remove_player(peer.player_id)
                if self.sess is not None:
                    self.sess.forget_peer(peer.player_id)
                self._peer_chat_last.pop(peer.player_id, None)
                if isinstance(getattr(self, "_map_votes", None), dict):
                    self._map_votes.pop(peer.player_id, None)
            self.peers.remove(peer)
            if self.sim is not None and self.sess is not None:
                self.sess.world = self.sim.snapshot_entities()
                self.sess.broadcast()
        if graceful:
            self._flush_and_close(peer)
        else:
            peer.close()
        # If somebody leaves during GET READY, don't start with a stale room
        # state or a vanished participant: cancel back to the host-start lobby.
        if self._session_phase == "countdown" and not self.peers:
            self._session_phase = "lobby"
            self._match_started = False
            self._countdown_left = 0.0
            self._intro_left = 0.0
            self._intro_armed = False
            self._acc = 0.0
        if self.peers and self._session_phase != "playing":
            self._publish_room_state(force=True)
        # If somebody leaves during GET READY, don't start with a stale room
        # state or a vanished participant: cancel back to the host-start lobby.
        if self._session_phase == "countdown" and not self.peers:
            self._session_phase = "lobby"
            self._match_started = False
            self._countdown_left = 0.0
            self._intro_left = 0.0
            self._intro_armed = False
            self._acc = 0.0
        if self.peers and self._session_phase != "playing":
            self._publish_room_state(force=True)

    def _update_network_warning(self):
        """Warn once when RTT is poor or live-match snapshots go stale."""
        stats = self.net_telemetry.stats()
        warning = ""
        if stats["quality"] == "poor":
            warning = "connection"
        elif self.session_phase() == "playing" and \
                stats["snapshot_age_ms"] is not None and \
                stats["snapshot_age_ms"] > 1500:
            warning = "updates"
        if warning and warning != self._net_warning:
            self._say("CONNECTION UNSTABLE" if warning == "connection"
                      else "HOST UPDATES ARE DELAYED", 3.0)
        elif self._net_warning and not warning:
            self._say("CONNECTION BACK TO NORMAL", 2.0)
        self._net_warning = warning

    def _begin_reconnect(self, reason):
        """Close the broken socket and retry its original invite briefly."""
        target = self._reconnect_target or self._peer_addr
        # The room token is required by the host. If this was an old/untokened
        # invite, do not spin through retries that cannot be accepted.
        if target is None or not getattr(self, "_join_token", None):
            self.leave_match()
            self.status = reason or "connection lost"
            self._say("CONNECTION LOST - REJOIN MANUALLY", 3.0)
            return False
        now = time.monotonic()
        if not self._reconnect_active:
            self._reconnect_active = True
            self._reconnect_target = target
            self._reconnect_deadline = now + RECONNECT_WINDOW_SECONDS
            self._reconnect_attempts = 0
        self._reconnect_connecting = False
        self._reconnect_next_attempt = now + 0.5
        self._teardown(announce_leave=False)
        self.mode = "reconnecting"
        detail = (reason or "Connection interrupted").rstrip(".")
        self.status = "%s. Trying to rejoin..." % detail
        self._say("CONNECTION LOST - TRYING TO REJOIN", 3.0)
        return True

    def _update_reconnect(self):
        """Retry the saved invite until it answers or the window expires."""
        now = time.monotonic()
        if not self._reconnect_active:
            self.mode = "panel"
            return
        if now >= self._reconnect_deadline:
            self._reconnect_active = False
            self._reconnect_connecting = False
            self._reconnect_target = None
            self.mode = "panel"
            self.status = "Could not rejoin. The match may have ended."
            self._say("REJOIN FAILED - TRY JOIN MATCH AGAIN", 4.0)
            return
        if now < self._reconnect_next_attempt:
            return
        self._reconnect_next_attempt = now + RECONNECT_RETRY_SECONDS
        self._reconnect_attempts += 1
        host, port = self._reconnect_target
        if not self._start_playing(host, port, reconnecting=True):
            self.mode = "reconnecting"
            self.status = "Still trying to rejoin... attempt %d" % (
                self._reconnect_attempts + 1)

    def _finish_reconnect(self):
        """Stop retries once the host has assigned the returning player."""
        if not self._reconnect_active:
            return
        self._reconnect_active = False
        self._reconnect_connecting = False
        self._reconnect_target = None
        self._reconnect_deadline = 0.0
        self._net_warning = ""
        if self._reconnect_restored:
            self._say("WELCOME BACK - YOUR PLACE AND SCORE ARE RESTORED", 3.0)
        else:
            self._say("REJOINED, BUT YOUR ROUND SCORE MAY HAVE RESET", 3.0)

    def _apply_assign_message(self, raw, start_udp=True):
        """Adopt host-assigned slot, map, mode, and optional UDP probe."""
        assigned = P.parse_assign(raw)
        if assigned is None:
            return False
        self.sess.local_id = assigned
        self._resume_token = P.assign_resume_token(raw)
        self._reconnect_restored = P.assign_resumed(raw)
        if start_udp:
            self._start_client_udp(P.assign_udp_token(raw))
        host_map = P.assign_map(raw)
        self._adopt_host_map(host_map)
        host_mode = P.assign_mode(raw)
        if host_mode in AR.MODES:
            self.mode_name = host_mode
        if self.view is not None:
            self.view._local_id = assigned
        self._finish_reconnect()
        return True

    def _handle_host_message(self, raw):
        """Process one host control/state message (from Direct RUDP or TCP).

        Returns False if the session terminated (kick / host left).
        """
        pong = P.parse_pong(raw)
        if pong is not None:
            if self.net_telemetry.accept_pong(pong) and self.wire is not None:
                self.wire.pace_sample(self.net_telemetry._last_rtt_sample)
            return True
        body = P.parse_match_chat(raw)
        if body is not None:
            self._push_chat(P.match_chat_author(raw)
                            or P.default_name(self.sess.local_id),
                            body)
            return True
        reason = P.parse_kick(raw)
        if reason is not None:
            self._end_session_remotely(reason or "the host removed you")
            return False
        gone = P.parse_host_left(raw)
        if gone is not None:
            self._end_session_remotely(gone or "host ended the session")
            return False
        if P.parse_assign(raw) is not None:
            self._apply_assign_message(raw, start_udp=True)
            return True
        cands = P.parse_udp_candidates(raw)
        if cands is not None:
            self._udp_candidates = udp_punch.merge_candidates(
                cands, self._udp_candidates)
            if not self._udp_active:
                self._udp_punch_until = max(
                    self._udp_punch_until, time.monotonic() + 10.0)
                self._send_udp_probe()
            return True
        msg = P.parse_snapshot(raw)
        if msg is not None:
            self.sess._accept_snapshot(P.make_snapshot(*msg))
            self.net_telemetry.note_snapshot(msg[0])
            tick = msg[0]
            is_newer = (
                self._latest_snap_tick is None
                or tick == self._latest_snap_tick
                or self.sess._seq_after(tick, self._latest_snap_tick)
            )
            if is_newer:
                self._latest_snap_tick = tick
                self._latest_snap_at = time.monotonic()
                self._reconcile_local(msg[1])
        elif P.parse_events(raw) is not None:
            self.sess._accept_events(raw)
        state = P.parse_match_state(raw)
        if state is not None:
            if "session_phase" in state:
                self._apply_room_state(state)
            else:
                state["session_phase"] = self._match_state.get(
                    "session_phase", "lobby")
                if "roster" not in state and "roster" in self._match_state:
                    state["roster"] = self._match_state["roster"]
            self._sync_dead(state)
            self._sync_respawn(state)
            self._match_state.update(state)
            # A host map/mode switch arrives on ordinary state packets too:
            # adopt the published map (view + predictor) before snapshots
            # of the new arena start landing on the old view.
            self._adopt_host_map(state.get("map_name"))
            if state.get("mode") in AR.MODES:
                self.mode_name = state["mode"]
            df_in = state.get("defusal")
            if isinstance(df_in, dict):
                ap = int(df_in.get("act_p", -1))
                ak = df_in.get("act_k", "")
                au = float(df_in.get("act_u", 0.0))
                now_m = time.monotonic()
                if ap >= 0 and ak in ("plant", "defuse"):
                    has_k = ap in (df_in.get("kit") or ())
                    dur_s = ((DF.PLANT_TICKS if ak == "plant"
                              else (DF.DEFUSE_KIT_TICKS if has_k else DF.DEFUSE_TICKS))
                             / float(TICK_RATE))
                    cur = self._df_act_client
                    if cur is None or cur["pid"] != ap or cur["kind"] != ak:
                        self._df_act_client = {
                            "pid": ap, "kind": ak, "has_kit": has_k,
                            "u": au, "dur": dur_s, "started_at": now_m,
                        }
                    else:
                        cur["dur"] = dur_s
                        cur["has_kit"] = has_k
                        diff = au - cur["u"]
                        if diff > 0.04 or abs(diff) > 0.18:
                            cur["u"] = max(0.0, min(0.995, cur["u"] + diff * 0.45))
                elif self._df_act_client is not None:
                    if now_m - self._df_act_client.get("started_at", 0.0) > 0.60:
                        self._df_act_client = None
        return True

    def _drop_bootstrap_tcp_if_udp_live(self):
        """Keep playing on 100% pure Direct UDP if the bootstrap TCP socket drops."""
        if (self._udp_active and self.udp_sock is not None
                and (time.monotonic() - self._udp_last_rx) < HOST_SILENCE_TIMEOUT):
            sock, self.sock = self.sock, None
            self.wire = None
            self._udp_only_client = True
            self._udp_unproven_since = time.monotonic()
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass
            return True
        return False

    def _udp_died_with_tcp(self):
        """True when UDP stayed silent after the bootstrap TCP link closed.

        The host closes TCP and forgets the UDP token together when it drops a
        peer, so datagrams heard before the close prove nothing.
        """
        since = self._udp_unproven_since
        if since is None:
            return False
        # Datagrams already in flight at the close arrive just after it.
        if self._udp_last_rx > since + UDP_CLOSE_DRAIN_SECONDS:
            self._udp_unproven_since = None
            return False
        limit = (UDP.UDP_STALE_SECONDS if self.session_phase() == "playing"
                 else UDP.UDP_LOBBY_STALE_SECONDS)
        return time.monotonic() - since > limit

    def _update_client(self, keys, mouse, dt):
        """Receive host state, submit gated input, and render-predict locally."""
        sock = self.sock
        if sock is None and not self._udp_only_client:
            return
        self._pump_udp_client()
        # Drain Reliable-UDP control/state messages delivered over Direct P2P UDP.
        rudp_msgs = []
        with self._client_rudp_lock:
            while self._client_rudp_inbox:
                rudp_msgs.append(self._client_rudp_inbox.popleft())
        for raw in rudp_msgs:
            if not self._handle_host_message(raw):
                return
        # Watchdog: the host owns the match, so total silence means the
        # session is over even if the socket never reports it.
        if self._last_recv is not None and time.monotonic() - self._last_recv \
                > HOST_SILENCE_TIMEOUT:
            self._end_session_remotely(
                "Host stopped responding", reconnect=True)
            return
        if self._udp_died_with_tcp():
            self._end_session_remotely(
                "Connection closed unexpectedly", reconnect=True)
            return
        chunk = None
        if sock is not None:
            try:
                chunk = sock.recv(65536)
            except BlockingIOError:
                chunk = None
            except OSError:
                if not self._drop_bootstrap_tcp_if_udp_live():
                    self._end_session_remotely(
                        "Connection interrupted", reconnect=True)
                    return
                chunk = None
            if chunk == b"":
                if not self._drop_bootstrap_tcp_if_udp_live():
                    self._end_session_remotely(
                        "Connection closed unexpectedly", reconnect=True)
                    return
                chunk = None
        if chunk:
            self._last_recv = time.monotonic()
            self.buf += chunk
            while b"\n" in self.buf:
                line, self.buf = self.buf.split(b"\n", 1)
                if not line.strip():
                    continue
                raw = P.decode(line)
                if not isinstance(raw, dict):
                    continue
                if not self._handle_host_message(raw):
                    return

        # Measure client-observed round-trip time without tying diagnostics to
        # simulation ticks. This runs in the frozen lobby too, which makes the
        # connection indicator useful before the match starts.
        ping_now = time.monotonic()
        # Keep 2 Hz pings on both UDP and TCP: doubles as a zero-stall lobby
        # keepalive on UDP and drives fast upstream TCP pacing on fallback.
        self.net_telemetry.PING_INTERVAL = 0.5
        if self.net_telemetry.ping_due(ping_now):
            nonce = self.net_telemetry.begin_ping(ping_now)
            sent_udp_ping = False
            use_udp_ping = (
                self._udp_active
                and self.udp_sock is not None
                and self._udp_peer_addr is not None
                and self._udp_token
            )
            if use_udp_ping:
                ping_pkt = P.make_ping(nonce)
                ping_pkt["u"] = self._udp_token
                encoded = UDP.encode_datagram(ping_pkt)
                if encoded is not None:
                    try:
                        (self._client_relay_shim or self.udp_sock).sendto(
                            encoded, self._udp_peer_addr)
                        sent_udp_ping = True
                    except OSError:
                        sent_udp_ping = False
                if not sent_udp_ping and not self._udp_only_client:
                    self._request_udp_fallback()
            if not sent_udp_ping and self.wire is not None:
                self.wire._send(P.make_ping(nonce))

        # Jitter-adaptive interpolation delay (bounded inside MAX_REWIND_TICKS):
        # 60 Hz direct P2P UDP snapshots sit at 17 ms (~1 tick) on clean links,
        # expanding smoothly only if real network jitter appears; 20 Hz TCP
        # fallback stays at 100..195 ms.
        jitter_s = (self.net_telemetry._jitter or 0.0) / 1000.0
        if self._udp_active:
            base_delay = 0.017
            target_delay = max(base_delay, min(0.110, base_delay + jitter_s * 1.4))
            slew_rate = 0.35
        else:
            base_delay = 0.100
            target_delay = max(base_delay, min(0.195, base_delay + jitter_s * 1.35))
            slew_rate = 0.12
        cur_delay = self.sess._buf.interp_delay
        slew = min(abs(target_delay - cur_delay), max(0.0, dt) * slew_rate)
        if target_delay > cur_delay:
            self.sess._buf.interp_delay = cur_delay + slew
        elif target_delay < cur_delay:
            self.sess._buf.interp_delay = cur_delay - slew

        # Continuous zero-sawtooth client clock: project estimated host tick
        # forward from the latest snapshot's wire arrival timestamp so the PLL
        # never oscillates against stepped packet cadence.
        if self._latest_snap_tick is not None:
            latest = float(self._latest_snap_tick)
            now_clk = time.monotonic()
            rx_at = self._latest_snap_rx or self._latest_snap_at or now_clk
            est_host = latest + max(0.0, min(0.25, now_clk - rx_at)) * TICK_RATE
            if self._client_tick <= 0:
                self._client_tick = est_host
            else:
                self._client_tick += dt * TICK_RATE
                err = est_host - self._client_tick
                snap_limit = max(8.0, self.sess._buf.interp_delay * TICK_RATE * 1.8)
                if abs(err) > snap_limit:
                    self._client_tick = est_host
                elif abs(err) > 0.60:
                    self._client_tick += max(-0.25, min(0.25, err * 0.08))
                elif abs(err) > 0.18:
                    self._client_tick += err * 0.03
            self.sess.tick = self._client_tick
        world = self.sess.sample_world() or {}
        local_id = self.sess.local_id
        me = world.get(local_id)
        if me is not None:
            # Note: reconciliation happens where the snapshot is parsed,
            # against the authoritative entities. It must NOT run here
            # against ``me``, which came out of sample_world() and is
            # 100 ms behind the host.
            # Send input only once we know where we are. Guessing an origin
            # before the first snapshot is how players end up stuck inside
            # geometry on join.
            frozen = self.input_frozen() or self._composing
            still = self.paused or frozen or self._buy_open
            d3 = self._direct_3d()
            ax, ay = ((0, 0) if still else local_axes(keys))
            firing = bool(mouse[2]) and not still
            sprinting = bool(keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]) \
                and not still
            reloading = bool(keys[pygame.K_r]) and not still
            # Aim from the PREDICTED position, not the interpolated one. This
            # is the difference between the crosshair matching the cursor and
            # trailing it by 100 ms plus a round trip.
            origin = ((self._pred.x, self._pred.y)
                      if (self._pred is not None and self._pred.seeded)
                      else (me[2], me[3]))
            ads_on = bool(d3 and self.view.is_ads() and not still)
            pred_sprint = sprinting and not ads_on and (ay < 0 if (d3 and not still) else True)
            if d3:
                if firing:
                    # Host moves before calling _shoot(); converge from post-move origin.
                    shot_origin = origin
                    if self._pred is not None and self._pred.seeded and (ax or ay):
                        shot_spd = self._pred._speed_for(
                            pred_sprint, AR.weapon_stats(me[7])["move_mul"], ads_on, True)
                        shot_origin = AR.step_move(
                            origin[0], origin[1], ax, ay, shot_spd,
                            self._pred.walls, angle=self.view.look_sim_angle(),
                            local_move=True)
                    angle, aim_p = self.view.converged_aim(
                        shot_origin, world=world, local_id=local_id)
                else:
                    angle = self.view.look_sim_angle()
                    aim_p = self.view.effective_pitch()
            else:
                angle = self.view.aim_angle(mouse, origin)
                aim_p = None
            buttons = 0
            if firing:
                buttons |= P.F_FIRING
            if sprinting:
                buttons |= P.F_SPRINTING
            if reloading:
                buttons |= P.F_RELOAD
            if not still and keys[pygame.K_e]:
                buttons |= P.F_INTERACT
            if d3:
                buttons |= P.F_LOCAL_MOVE
                if ads_on:
                    buttons |= P.F_ADS
            # Match the host's short rewind window to the world time this
            # client actually renders (the same delayed clock used by the
            # snapshot interpolator). The host still decides the allowed age.
            with self.sess._buf_lock:
                render_tick = self.sess._buf.render_tick(self.sess.tick)
            msg_in = {"t": P.T_INPUT, "q": self.seq,
                     "mx": ax, "my": ay, "a": angle,
                     "b": buttons,
                     "rt": int(round(render_tick)) & 0xFFFFFFFF}
            if aim_p is not None:
                msg_in["p"] = round(aim_p, 2)
            if self._latest_snap_tick is not None:
                # Newest snapshot tick plus how long we have held it: the
                # host turns this into a true round trip for TCP pacing.
                msg_in["sk"] = int(self._latest_snap_tick) & 0xFFFFFFFF
                msg_in["sa"] = int((time.monotonic() - self._latest_snap_at)
                                   * 1000.0)
            if not frozen and self._want_weapon is not None:
                msg_in["w"] = self._want_weapon
            if not frozen and self._want_cycle:
                msg_in["c"] = 1
            if not frozen and self._want_drop:
                msg_in["dr"] = 1
            if not frozen and self._want_pickup:
                msg_in["pu"] = 1
            if not frozen and getattr(self, "_want_throw", 0):
                msg_in["th"] = self._want_throw
            if not frozen and self._want_melee:
                msg_in["me"] = 1
            if self._udp_active and self.udp_sock is not None:
                # Keep one-shot weapon/drop/pickup right on the direct UDP input
                # for 1-way 5-10 ms execution, AND mirror via Direct RUDP so
                # packet loss still guarantees delivery with zero TCP traffic.
                datagram = dict(msg_in)
                datagram["u"] = self._udp_token
                encoded = UDP.encode_datagram(datagram)
                sent_udp = False
                if encoded is not None:
                    try:
                        (self._client_relay_shim or self.udp_sock).sendto(
                            encoded, self._udp_peer_addr)
                        sent_udp = True
                    except OSError:
                        sent_udp = False
                if not sent_udp and not self._udp_only_client:
                    self._request_udp_fallback()
                    if self.wire is not None:
                        self.wire._send(msg_in)
                elif sent_udp:
                    action = P.make_action(
                        self.seq,
                        weapon=(None if frozen else self._want_weapon),
                        cycle=(not frozen and self._want_cycle),
                        drop=(not frozen and self._want_drop),
                        pickup=(not frozen and self._want_pickup),
                        throw=(0 if frozen else self._want_throw),
                        melee=(not frozen and self._want_melee))
                    if action is not None:
                        self._send_reliable(action)
            elif self.wire is not None:
                self.wire._send(msg_in)
            self.net_telemetry.note_input()
            # Predict the same movement locally, immediately. The host will
            # arrive here in RTT/2; the player should not have to wait.
            if self._pred is not None:
                pred_sprint = sprinting and not ads_on and (ay < 0 if d3 else True)
                self._pred.push(self.seq, ax, ay, angle, pred_sprint,
                                AR.weapon_stats(me[7])["move_mul"],
                                local_move=d3, ads=ads_on)
            self.seq = (self.seq + 1) & 0xFFFFFFFF
            self._want_weapon = None
            self._want_cycle = False
            self._want_drop = False
            self._want_pickup = False
            self._want_throw = 0
            self._want_melee = False
            # Local shot feel comes from the host's own F_FIRING flag, so the
            # camera kicks exactly when the host actually pulled the trigger
            # and not on a local guess.
            was_firing = self._local_firing_prev
            self._local_firing_prev = bool(me[8] & P.F_FIRING)
            if self._local_firing_prev and not was_firing:
                if d3:
                    tr_a, tr_p = self.view.converged_aim(
                        origin, world=world, local_id=local_id)
                    dist, hit, end3 = self._local_trace_3d(
                        origin, tr_a, tr_p, world, local_id, me[7])
                    self.view.on_local_shot(origin[0], origin[1], tr_a, dist,
                                            hit, me[7], end3=end3)
                else:
                    dist, hit = self._local_trace(me, world, local_id)
                    self.view.on_local_shot(origin[0], origin[1], me[4], dist,
                                            hit, me[7])

        # Authoritative events: hit markers, damage numbers, kill feed.
        self._play_events()

        # Remote shots feel. Detect when any other player starts firing,
        # and spawn their bullet bolt, casing, gunshot sound, and hit particles.
        live_pids = set(world.keys())
        for pid in list(self._remote_firing_prev.keys()):
            if pid not in live_pids:
                del self._remote_firing_prev[pid]

        for pid, ent in world.items():
            if pid == local_id or ent[6] == P.PS_DEAD:
                continue
            was_f = self._remote_firing_prev.get(pid, False)
            is_f = bool(ent[8] & P.F_FIRING)
            self._remote_firing_prev[pid] = is_f
            if is_f and not was_f:
                ev_t = (getattr(self, "_remote_shot_ev_seen", None) or {}).get(pid)
                if d3 and ev_t is not None and (time.monotonic() - ev_t) < 0.50:
                    continue
                if d3:
                    dist, _hit, end3 = self._local_trace_3d(
                        (ent[2], ent[3]), ent[4], 0.0, world, pid, ent[7])
                    self.view.on_remote_shot(
                        pid, ent[2], ent[3], ent[4], dist, False,
                        end3=end3, weapon=ent[7])
                else:
                    dist, hit = self._local_trace(ent, world, pid)
                    self.view.on_remote_shot(pid, ent[2], ent[3], ent[4], dist, hit)

        # Advance the local cosmetic timers (tracer, hit-confirm flash and
        # floating "HIT" markers). The host does this in _update_host; the
        # client never did, so its own hit markers never faded and hung in
        # the world.
        self.view.update_feel()
        if self.wire is not None:
            self.wire.flush()
        self.mode = "playing"
        if self._peer_addr:
            self.status = "connected to %s:%d" % self._peer_addr
        else:
            self.status = "connected"
        return True

    def _apply_room_state(self, state):
        """Apply host-owned lobby/countdown state without restarting the intro."""
        phase = state.get("session_phase")
        previous = self._match_state.get("session_phase", "lobby")
        if phase not in P.SESSION_PHASES:
            return
        self._session_phase = phase
        if phase == "lobby":
            self._intro_left = 0.0
            self._intro_armed = False
        elif phase == "warmup":
            self._intro_left = 0.0
            self._intro_armed = False
            if previous != "warmup":
                self._lobby_overlay = False
        elif phase == "countdown":
            remaining = state.get("countdown", INTRO_SECONDS)
            if previous != "countdown":
                self._intro_armed = False
                self._arm_intro(remaining)
            else:
                # Countdown packets correct drift only downward; network
                # jitter must never make an already elapsed second reappear.
                self._intro_left = min(self._intro_left, remaining)
        else:  # host says live: accept input only now
            self._intro_left = 0.0
            self._intro_armed = True

    def _reconcile_local(self, entities):
        """Feed the local player's authoritative state into the predictor.

        Called the moment a snapshot lands, before this frame's input is
        built, so the input is derived from the corrected position.
        """
        if self._pred is None:
            return
        me = None
        for ent in entities:
            if ent[0] == self.sess.local_id:
                me = ent
                break
        if me is None:
            return
        self._pred.reconcile(me[2], me[3], me[4], AR.entity_ack(me),
                             dead=(me[6] == P.PS_DEAD))

    def _play_events(self):
        """Turn the host's authoritative events into local feedback.

        This is what replaced the client's own re-trace. The host knows which
        shots connected; guessing against an interpolated world disagreed
        with it constantly, and a "HIT" on a wall shot is worse than no hit
        marker at all.
        """
        events = self.sess.drain_events()
        if not events:
            return
        local_id = self.sess.local_id
        # Pre-scan EV_HEADSHOT before EV_KILL (arena.py emits EV_KILL first).
        headshot_victims = {ev[2] for ev in events if ev[0] == P.EV_HEADSHOT}
        world_snap = None
        if self.sim is None and self.sess is not None:
            world_snap = self.sess.sample_world() or {}

        def _actor_info(pid):
            if self.sim is not None:
                st = self.sim.players.get(pid)
                if st is not None:
                    return (st["x"], st["y"]), st.get("weapon")
                return None, None
            ent = (world_snap or {}).get(pid)
            if ent is not None:
                return (ent[2], ent[3]), (ent[7] if len(ent) > 7 else None)
            return None, None

        # Process exact 3D bullet impacts (EV_WOUND) first so lethal hits seed
        # exact bone holes and ragdoll impulses before EV_KILL runs.
        wound_victims = set()
        if hasattr(self.view, "on_player_wound_3d"):
            for (kind, a, b, c, d, e) in events:
                if kind == P.EV_WOUND:
                    wound_victims.add(b)
                    y_m, zone, wpn = P.unpack_wound(c)
                    src_pos, _ = _actor_info(a)
                    self.view.on_player_wound_3d(
                        b, (d, e), y_m, zone=zone, weapon=wpn,
                        shooter_pos=src_pos)

        for (kind, a, b, c, d, e) in events:
            if kind == P.EV_HIT:
                if b not in wound_victims and hasattr(self.view, "on_player_hit_3d"):
                    src_pos, _ = _actor_info(a)
                    self.view.on_player_hit_3d(
                        b, (d, e), shooter_pos=src_pos,
                        is_headshot=(b in headshot_victims))
                # Damage numbers are for the victim; the shooter already gets
                # the hit marker. Showing both to both players is noise.
                if b == local_id:
                    self.view.spawn_damage_number(d, e, int(c))
                    if hasattr(self.view, "on_damage_from"):
                        src_pos = None
                        if self.sim is not None:
                            att = self.sim.players.get(a)
                            if att is not None:
                                src_pos = (att["x"], att["y"])
                        else:
                            w = self.sess.sample_world() or {}
                            att = w.get(a)
                            if att is not None:
                                src_pos = (att[2], att[3])
                        self.view.on_damage_from(src_pos)
                    taken = getattr(self, "_dmg_taken_life", None)
                    if taken is None:
                        taken = self._dmg_taken_life = {}
                    taken[a] = taken.get(a, 0) + int(c)
                elif a == local_id:
                    self.view.confirm_hit(d, e)
                    dealt = getattr(self, "_dmg_dealt_life", None)
                    if dealt is None:
                        dealt = self._dmg_dealt_life = {}
                    dealt[b] = dealt.get(b, 0) + int(c)
            elif kind == P.EV_HEADSHOT:
                if a == local_id and hasattr(self.view, "confirm_headshot"):
                    self.view.confirm_headshot(d, e)
            elif kind == P.EV_KILL:
                is_hs = (b in headshot_victims)
                self._killfeed.append([0, a, b, int(c), is_hs])
                if hasattr(self.view, "on_player_kill_3d"):
                    k_pos, k_wpn = _actor_info(a)
                    self.view.on_player_kill_3d(
                        victim_id=b, killer_id=a, killer_pos=k_pos,
                        killer_weapon=(P.WPN_MELEE if int(c) == P.WPN_MELEE else k_wpn),
                        is_headshot=is_hs,
                        victim_pos=(d, e))
                # Death and kill get their own sounds, and they are different
                # sounds on purpose: hearing the same cue for "I got them" and
                # "I am dead" teaches a player nothing about which one happened.
                if b == local_id:
                    self._last_killer = None if a == b else a
                    dealt_m = getattr(self, "_dmg_dealt_life", {})
                    self._death_recap = (
                        a, int(c), is_hs,
                        int(dealt_m.get(a, 0)) if a != b else 0,
                    )
                    self._dmg_dealt_life = {}
                    self._dmg_taken_life = {}
                    # Start the countdown NOW rather than waiting for the next
                    # rules packet. Those arrive at 2 Hz, so waiting for one
                    # would leave up to half a second of a dead player with no
                    # clock at all -- which is precisely the "dimmed sprite"
                    # this is meant to replace.
                    self._respawn[local_id] = AR.RESPAWN_SECONDS
                    # Watermark: samples taken up to now describe us alive.
                    self._death_sample_tick = self._host_tick_now()
                    self.view.on_local_death()
                elif a == local_id:
                    self.view.on_local_kill()
                    self._kill_confirm = (
                        self.name_of(b), AR.kill_name(int(c)),
                        is_hs, _now_ms(), 1750,
                    )
            elif kind == P.EV_PICKUP:
                self.view.on_pickup(d, e, int(b))
                if a == local_id:
                    code = int(c)
                    wname = AR.weapon_stats(b)["name"]
                    key_num = {P.WPN_OS12: 2, P.WPN_K9: 3, P.WPN_SHOTGUN: 4}.get(b)
                    if code == AR.PK_STOWED and key_num:
                        self._say("%s STOWED [%d]" % (wname, key_num), 1.6)
                    elif code == AR.PK_REFILL:
                        self._say("+%s AMMO" % wname, 1.4)
                    elif code == AR.PK_LOOT_DROP:
                        self._say("LOOTED %s" % wname, 1.6)
                    elif code == AR.PK_HEALTH:
                        self._say("+40 HP", 1.2)
                    elif code == AR.PK_ARMOUR:
                        self._say("+60 ARMOUR", 1.2)
                    elif code == AR.PK_DROPPED:
                        self._say("DROPPED %s" % wname, 1.4)
                    elif code == AR.PK_SWAPPED:
                        self._say("PICKED UP %s" % wname, 1.6)
            elif kind == P.EV_STREAK:
                if a == local_id:
                    from ui import mp_hud as _mphud
                    if int(c) == 1:
                        _mphud.play_combat_audio("shutdown")
                        self._callout = (
                            "KRAPNET // PRIORITY TARGET",
                            "SHUTDOWN",
                            "ENDED x%d KILL STREAK" % int(b),
                            (238, 108, 88), _now_ms(), 2400,
                        )
                    else:
                        lbl = {3: "KILLING SPREE", 5: "RAMPAGE",
                               7: "UNSTOPPABLE"}.get(int(b), "STREAK")
                        _mphud.play_combat_audio("streak")
                        self._callout = (
                            "KRAPNET // MOMENTUM",
                            "%s  x%d" % (lbl, int(b)),
                            "UNBROKEN ELIMINATIONS",
                            (255, 176, 64), _now_ms(), 2400,
                        )
            elif kind == P.EV_ASSIST:
                if a == local_id:
                    self._say("+ASSIST  ·  %s" % self.name_of(b).upper(), 1.6)
            elif kind == P.EV_SHOT:
                if self.sim is None and a != local_id and self._direct_3d():
                    wpn, y_m, hit_p = P.unpack_shot(b)
                    pitch = P.unpack_pitch(c)
                    end3 = (d * AR.K_3D, y_m, -e * AR.K_3D)
                    ent_snap = (world_snap or {}).get(a)
                    if ent_snap is not None:
                        sx, sy, sang = ent_snap[2], ent_snap[3], ent_snap[4]
                    else:
                        src_pos, _ = _actor_info(a)
                        sx, sy = src_pos if src_pos is not None else (d, e)
                        sang = 0.0
                    dist = ((d - sx) ** 2 + (e - sy) ** 2) ** 0.5
                    if hasattr(self, "_remote_shot_ev_seen"):
                        self._remote_shot_ev_seen[a] = time.monotonic()
                    if hasattr(self.view, "set_remote_pitch"):
                        self.view.set_remote_pitch(a, pitch)
                    self.view.on_remote_shot(
                        a, sx, sy, sang, dist, hit_p, end3=end3, weapon=wpn)
            elif kind == P.EV_EMPTY:
                # Only for the person who pulled the trigger. Playing it for
                # everyone would fill the arena with clicks from dry players
                # across the map.
                if a == local_id:
                    self.view.on_empty_click()
            elif kind == P.EV_BOMB:
                from core.config import audio as _aud
                code = int(b)
                if code == DF.BEV_PLANT_START:
                    if self.sim is None:
                        self._df_act_client = {
                            "pid": int(a), "kind": "plant", "has_kit": False,
                            "u": 0.0, "dur": DF.PLANT_TICKS / float(TICK_RATE),
                            "started_at": time.monotonic(),
                        }
                elif code == DF.BEV_DEFUSE_START:
                    if self.sim is None:
                        hk = bool(int(c))
                        self._df_act_client = {
                            "pid": int(a), "kind": "defuse", "has_kit": hk,
                            "u": 0.0,
                            "dur": ((DF.DEFUSE_KIT_TICKS if hk else DF.DEFUSE_TICKS)
                                    / float(TICK_RATE)),
                            "started_at": time.monotonic(),
                        }
                elif code == DF.BEV_ACTION_CANCEL:
                    if self.sim is None and self._df_act_client is not None:
                        if self._df_act_client["pid"] == int(a):
                            self._df_act_client = None
                elif code == DF.BEV_KEYPAD:
                    from ui import mp_hud as _mphud
                    _mphud.play_combat_audio("bomb_keypad")
                elif code == DF.BEV_BEEP:
                    from ui import mp_hud as _mphud
                    _mphud.play_combat_audio("bomb_beep", pos=(d, e),
                                             listener=self.view._listener)
                elif code == DF.BEV_PLANTED:
                    self._df_act_client = None
                    from ui import mp_hud as _mphud
                    _mphud.play_combat_audio("bomb_plant")
                    self._callout = (
                        "SZ-84 CHARGE ARMED",
                        "BOMB PLANTED",
                        "40 SECOND FUSE ACTIVE",
                        (238, 108, 88), _now_ms(), 2800,
                    )
                elif code == DF.BEV_DEFUSED:
                    self._df_act_client = None
                    from ui import mp_hud as _mphud
                    _mphud.play_combat_audio("bomb_defuse")
                    self._callout = (
                        "SECTOR SECURED",
                        "CHARGE DEFUSED",
                        "SZ-84 DISARMED",
                        (155, 194, 134), _now_ms(), 2600,
                    )
                elif code == DF.BEV_EXPLODED:
                    self._df_act_client = None
                    self._say("SZ-84 DETONATED", 2.8)
                    _aud.play("explosion", volume=0.95)
                    _aud.play_3d("explosion", (d, e), self.view._listener,
                                 max_dist=2600.0, base_volume=0.72)
                    if hasattr(self.view, "on_bomb_exploded"):
                        self.view.on_bomb_exploded((d, e))
                    if self.sim is not None:
                        self._publish_room_state(force=True)
                elif code == DF.BEV_DROPPED:
                    self._df_act_client = None
                    self._say("BOMB DROPPED", 2.0)
                elif code == DF.BEV_PICKUP:
                    if a == local_id:
                        self._say("CARRYING SZ-84 CHARGE", 2.0)
                    _aud.play("pickup", volume=0.45)
                elif code in (DF.BEV_ROUND_WIN, DF.BEV_ROUND_DRAW):
                    self._df_act_client = None
                elif code == DF.BEV_HALFTIME:
                    self._df_act_client = None
                    self._callout = (
                        "OPERATION INTERMISSION",
                        "HALFTIME  ·  SIDES SWAPPED",
                        "PISTOL ROUND RESET",
                        (255, 176, 64), _now_ms(), 3200,
                    )
                    self._buy_open = False
                elif code == DF.BEV_BUY_OK and a == local_id:
                    _aud.play("pickup", volume=0.42)
            elif kind == P.EV_UTIL:
                from ui import mp_hud as _mphud
                ucode = int(b)
                if ucode == AR.UEV_THROW:
                    _mphud.play_combat_audio("util_throw")
                elif ucode == AR.UEV_SMOKE_BLOOM:
                    _mphud.play_combat_audio("smoke_bloom")
                    if self.view is not None and hasattr(self.view, "on_util_burst"):
                        self.view.on_util_burst(AR.UTIL_SMOKE, d, e)
                elif ucode == AR.UEV_MOLOTOV_BURN:
                    _mphud.play_combat_audio("molotov_burn")
                    if self.view is not None and hasattr(self.view, "on_util_burst"):
                        self.view.on_util_burst(AR.UTIL_MOLOTOV, d, e)
                elif ucode == AR.UEV_FLASH_BURST:
                    _mphud.play_combat_audio("flash_bang")
                    if self.view is not None and hasattr(self.view, "on_util_burst"):
                        self.view.on_util_burst(AR.UTIL_FLASH, d, e)
                elif ucode == AR.UEV_FLASH_HIT:
                    v_pid = (int(c) >> 8) & 0xFFFF
                    v_str = int(c) & 0xFF
                    if v_pid == local_id and self.view is not None:
                        dur = 2.6 * (v_str / 100.0)
                        self.view._flash_blind = max(getattr(self.view, "_flash_blind", 0.0), dur)
                        if v_str >= 45:
                            _mphud.play_combat_audio("tinnitus")

    def _down_ids(self):
        """Every slot that should currently have a body on the floor.

        The dead set, minus any slot the newest snapshot says is standing. Two
        sources are needed because each alone is wrong:

        - the dead set is authoritative for every slot. On the host it is read
          straight from the sim it owns; on a client it comes from the host's
          ``dead`` table. Neither side infers it from the respawn countdown,
          which lists only slots whose timer still has seconds left and so
          drops anybody killed without a wait -- including us, since our own
          EV_KILL fires before the packet that would describe the death.
        - the locally ticked respawn countdown is used only for our OWN slot on
          a client. It can outlive the death it was started for (the host
          revives a slot the moment its timer expires, while our clock runs on
          clamped frame dt), and a player who is back on their feet must never
          be drawn flat -- that leaves the real sprite undrawn.

        Remote slots are also dropped once a sample newer than our death shows
        them standing. Our own death is the one case
        where the countdown legitimately runs ahead of the evidence: EV_KILL
        starts it the frame we die, and the snapshot carrying our PS_DEAD bit
        lands up to 100ms later. Requiring proof for ourselves would delete the
        corpse at exactly the moment the player is looking for it.
        """
        # The host owns the sim, so its dead set is exact on every frame and
        # nothing else is consulted. The local countdown runs on the clamped
        # frame dt (MAX_DT), so below 20 fps it falls behind the sim's tick
        # clock; trusting it here kept a respawned remote "down" for seconds,
        # drawn as a corpse where they died while they walked around unseen.
        if self.sim is not None:
            return {pid for pid, st in self.sim.players.items() if st["dead"]}
        me = self.sess.local_id if self.sess is not None else None
        # Remotes: the host's dead table alone. Their countdown is seeded from
        # the same packet, so it adds nothing during the wait and only lags
        # behind the revive afterwards, for the same clamped-dt reason.
        waiting = set(self._host_dead)
        # Ourselves: EV_KILL starts our countdown before the packet lands. A
        # countdown that has finished is not evidence of anything -- but only
        # for a slot the countdown was ever started FOR. The tolerance is one
        # frame: dt accumulates in floats, so a timer that has run out
        # routinely lands at 5e-15 rather than 0.
        if me is not None and me in self._respawn:
            if self._respawn[me] > STEP:
                waiting.add(me)
            else:
                waiting.discard(me)
        revived = {pid for pid in self._alive_from_world() if pid != me}
        if revived:
            waiting -= revived
        return waiting

    def _host_tick_now(self):
        """Newest host tick we have any data for, or None."""
        sess = self.sess
        if sess is None:
            return None
        with sess._buf_lock:
            newest = sess._buf.latest_tick()
        if newest is not None:
            return newest
        snap = getattr(self, "_latest_snap_tick", None)
        return int(snap) if snap is not None else None

    def _alive_from_world(self):
        """Slots a sample NEWER than our death reports as standing.

        Only PS_DEAD counts, and only from a snapshot taken after the kill: a
        world sampled before the death still shows full health, and trusting it
        would erase the corpse on the very frame it appeared. A slot missing
        from the sample entirely stays as it was -- absence means "not yet",
        not "alive".
        """
        sess = self.sess
        if sess is None or self._death_sample_tick is None:
            return set()
        with sess._buf_lock:
            newest = sess._buf.latest_tick()
        if newest is None or newest <= self._death_sample_tick:
            return set()
        world = sess.sample_world() or ()
        ents = world.values() if isinstance(world, dict) else world
        out = set()
        for ent in ents:
            try:
                if ent[6] != P.PS_DEAD:
                    out.add(ent[0])
            except (IndexError, TypeError):
                continue
        return out

    def _sync_dead(self, state):
        """Adopt the host's published set of downed slots."""
        dead = state.get("dead")
        if isinstance(dead, (list, tuple, set)):
            self._host_dead = set(dead)

    def _sync_respawn(self, state):
        """Reconcile the local respawn countdown against the host's packet.

        The host publishes seconds-remaining at 2 Hz, which is far too coarse
        to count down on: between two packets a three-second timer would sit
        frozen and then jump. So the host's number is used only to START a
        countdown that has not begun, and to restart one whose local clock has
        already expired while the host still says there is time.

        It is deliberately never allowed to LENGTHEN a countdown that is
        already running. Packets are sampled at different points in the same
        timer, and a respawn clock that can jump back up reads as a stutter --
        or worse, as the host resetting you mid-respawn.

        A player missing from the host's table is NOT removed here. Absence is
        only weak evidence: a packet built just before the kill also lacks
        them, and deleting on that would wipe a countdown the EV_KILL event
        just started. The local clock clears the entry on its own.
        """
        host = state.get("respawn")
        if not isinstance(host, dict):
            return
        for key, secs in host.items():
            try:
                pid = int(key)
            except (TypeError, ValueError):
                continue
            try:
                secs = float(secs)
            except (TypeError, ValueError):
                continue
            if self._respawn.get(pid, 0.0) <= 0.0 and secs > 0.0:
                self._respawn[pid] = secs

    def _tick_respawn(self, dt):
        """Count the local respawn timers down. Once per frame."""
        local_id = self.sess.local_id if self.sess is not None else 0
        for pid in list(self._respawn.keys()):
            left = self._respawn[pid] - dt
            if left <= 0.0:
                del self._respawn[pid]
                if pid == local_id:
                    self._last_killer = None
            else:
                self._respawn[pid] = left

    def _advance_killfeed(self):
        """Age the kill feed and drop rows that have faded out."""
        for row in self._killfeed:
            row[0] += 1
        self._killfeed = [r for r in self._killfeed if r[0] < KILLFEED_FRAMES]

    # ── in-match chat ──

    def _push_chat(self, author, text):
        """Record a chat line locally. Newest last."""
        self._chat_messages.append([0, str(author)[:NAME_CHARS],
                                    str(text)[:CHAT_MAX_INPUT]])
        if len(self._chat_messages) > CHAT_MAX_MESSAGES:
            del self._chat_messages[:len(self._chat_messages) - CHAT_MAX_MESSAGES]

    def _age_chat(self):
        for row in self._chat_messages:
            row[0] += 1
        self._chat_messages = [r for r in self._chat_messages
                               if r[0] < CHAT_IDLE_FRAMES + CHAT_LINE_H * CHAT_VISIBLE]

    def kick_peer(self, peer, reason="removed by the host"):
        """Host only: remove one player, and say so before closing the socket.

        Sent on the peer's OWN wire rather than through the session, because
        Fanout would broadcast the kick to everyone -- which would tell the
        whole room who was removed, and is not what a kick is.

        The packet exists at all because the alternative is a closed socket.
        A client that only sees that reports its own connection dropping, and
        the player is told to check their wifi for something a human did.
        """
        if self.mode != "hosting" or peer not in self.peers:
            return False
        name = peer.name or (self.name_of(peer.player_id)
                             if peer.player_id is not None else "a player")
        try:
            peer.send_reliable(P.make_kick(reason))
        except Exception:
            # A dead socket is the peer's problem, not ours. The drop below is
            # still the correct outcome either way.
            pass
        self._drop_peer(peer, graceful=True)
        self._say("%s REMOVED" % name.upper())
        return True

    def kick_players(self):
        """Remove every connected player but stay in the room.

        The host keeps the lobby, the room code and the sim: they are still
        hosting, just with an empty room, and can start again as soon as
        somebody rejoins. Ending the session instead would throw away the
        room code that was just read out to a group chat.
        """
        if self.mode != "hosting":
            return 0
        count = 0
        for peer in list(self.peers):
            if self.kick_peer(peer, "removed by the host"):
                count += 1
        self._session_phase = "lobby"
        self._match_started = False
        self._countdown_left = 0.0
        self._intro_left = 0.0
        self._intro_armed = False
        self._acc = 0.0
        self._round_end_played = False
        return count

    def _relay_match_chat(self, peer, text):
        """Host only: pass one client's chat line on to the whole match.

        The host is the relay because it is the only party every client is
        connected to. Re-broadcasting a sanitized copy -- rather than passing
        the raw packet through -- is what makes the sender's name come from
        the host's roster, so a client cannot post a line under somebody
        else's name by putting their handle in the payload.
        """
        if self.sim is None or self.sess is None:
            return False
        pid = peer.player_id
        if pid is None:
            return False
        # Per-sender rate floor. Without it one client can fill every other
        # player's chat panel faster than they can read, which in a match is
        # indistinguishable from being grieffed. Refused silently: telling
        # the spammer they were throttled only invites a lower rate.
        now = time.monotonic()
        last = self._peer_chat_last.get(pid)
        if last is not None and now - last < CHAT_MIN_GAP:
            return False
        self._peer_chat_last[pid] = now
        author = peer.name or self.name_of(pid)
        self._push_chat(author, text)
        # To every peer EXCEPT the sender. The sender already echoed its own
        # line locally in send_match_chat (waiting a round trip to see your
        # own message feels like it was dropped), so including it here showed
        # the sender every one of its lines twice while everyone else saw it
        # once. A chat log that differs between clients is not a conversation,
        # but neither is one where your own lines are doubled.
        msg = P.make_match_chat(text)
        if msg is None:
            return False
        if author:
            msg["by"] = author
        for other in list(self.peers):
            if other is peer or other.player_id is None:
                continue
            try:
                other.send_reliable(msg)
            except Exception:
                pass
        return True

    def send_match_chat(self):
        """Submit whatever is in the composer."""
        text = P.sanitize_chat(self._chat_input)
        self._chat_input = ""
        self._composing = False
        if text is None:
            return False
        if self.mode == "hosting":
            # The host has no socket of its own to send on, so its line goes
            # straight into the shared transcript and out to every client.
            self._push_chat(self.play_name(), text)
            if self.sess is not None:
                self.sess.send_match_chat(text, author=self.play_name())
            return True
        if (self.wire is not None or self._udp_active) and self.sess is not None:
            # Echo locally too. Waiting for the host's relay to come back
            # would make your own message feel dropped on a bad connection,
            # and the host attributes it to its own roster anyway.
            self._push_chat(self.play_name(), text)
            self.sess.send_match_chat(text)
            return True
        return False

    def toggle_chat(self):
        """Open or close the composer.

        Opening is explicit because closing is not a separate keypress: Enter
        both opens and submits. That means there is no "cancel" gesture, so
        Esc is it -- and Esc is already the game's universal "back out of
        this", which is exactly the right meaning here.
        """
        self._composing = not self._composing
        if not self._composing:
            self._chat_input = ""

    def _chat_event(self, event):
        """Keyboard input for the open composer. Returns True when consumed.

        Every key is consumed, including keys with no character: while the
        composer is open, a WASD press must not strafe and a 1 must not
        switch weapons. Returning False for those would let a player walk off
        a ledge while typing "gg".
        """
        if event.type != pygame.KEYDOWN:
            return False
        if event.key == pygame.K_ESCAPE:
            self._composing = False
            self._chat_input = ""
            return True
        if event.key == pygame.K_RETURN or event.key == pygame.K_KP_ENTER:
            self.send_match_chat()
            return True
        if event.key == pygame.K_BACKSPACE:
            self._chat_input = self._chat_input[:-1]
            return True
        if event.key == pygame.K_v and (
                event.mod & (pygame.KMOD_CTRL | pygame.KMOD_META)):
            paste = clipboard_text(CHAT_MAX_INPUT - len(self._chat_input))
            if paste:
                self._chat_input += paste
            return True
        if event.unicode and event.unicode.isprintable() \
                and len(self._chat_input) < CHAT_MAX_INPUT:
            self._chat_input += event.unicode
            return True
        return True

    def _draw_chat(self, surface):
        """The match chat panel: transcript, then the composer.

        Bottom-right, above the loadout and clear of the kill feed, because
        that corner is the only part of a firefight screen nothing else
        claims. The transcript stays readable with the composer CLOSED: you
        can be shot on the way to the reply, so a message cannot vanish the
        instant you stop typing.

        The panel is sized from the lines it is actually going to draw. It
        used to be a fixed CHAT_VISIBLE count with the transcript clipped to
        whatever fitted, which silently ate the OLDEST line -- so a message
        you had read appeared and disappeared depending on how many had piled
        up behind it.
        """
        if not self._chat_messages and not self._composing:
            return
        try:
            font = self._font(12, False, True)
            bold = self._font(12, True, True)
        except Exception:
            return
        w, h = surface.get_width(), surface.get_height()
        # Lines newest-at-the-bottom, so the newest thing you were told is the
        # one nearest the composer and never scrolled off the top.
        want = (CHAT_VISIBLE if self._composing else CHAT_IDLE_VISIBLE) * 2
        lines = []
        for age, author, text in self._chat_messages[-want:]:
            lines.append(("head", "[%s]" % author, author))
            lines.append(("body", text, None))
        if not lines and not self._composing:
            return
        composer_h = CHAT_LINE_H + 6 if self._composing else 0
        ph = len(lines) * CHAT_LINE_H + 14 + composer_h
        pw = 320
        px, py = w - pw - 12, h - ph - 46
        panel = pygame.Rect(px, py, pw, ph)
        bg = pygame.Surface((pw, ph), pygame.SRCALPHA)
        bg.fill((6, 7, 9, 205))
        surface.blit(bg, panel.topleft)
        pygame.draw.rect(surface, (44, 34, 22), panel, 1)
        y = py + 6
        for kind, text, author in lines:
            col = P.color_for(author) if (kind == "head" and author) else C_DIM
            if kind == "body":
                col = (198, 204, 214)
            surf = (bold if kind == "head" else font).render(text, True, col)
            surface.blit(surf, (px + 8, y))
            y += CHAT_LINE_H
        if self._composing:
            rule_y = py + ph - composer_h - 4
            pygame.draw.line(surface, (80, 62, 40), (px + 6, rule_y),
                             (px + pw - 6, rule_y), 1)
            caret = "|" if (_now_ms() // 500) % 2 else " "
            shown = self._clip("> " + self._chat_input + caret, font, pw - 18)
            surface.blit(font.render(shown, True, (170, 200, 210)),
                         (px + 8, rule_y + 4))

    def _local_trace(self, me, world, local_id):
        """Cosmetic client-side trace for tracer length only.

        Uses the same ``arena.hitscan`` the host uses, against the
        interpolated world, so the tracer stops roughly where the shot did.
        It is view-only: nothing here feeds back into the match, and the
        hit/no-hit decision comes from the host's events instead.
        """
        targets = [(pid, e[2], e[3]) for pid, e in world.items()
                   if pid != local_id and e[6] != P.PS_DEAD]
        kind, _tid, dist = AR.hitscan(me[2], me[3], me[4],
                                      self.view.walls + AR.build_prop_rects(self.map_name, self.view.map_rows),
                                      targets)
        return dist, kind == "player"

    def _local_trace_3d(self, origin, angle, pitch, world, local_id, weapon):
        """Cosmetic 3D client tracer endpoint matching host hitscan3d."""
        targets = [(pid, e[2], e[3]) for pid, e in world.items()
                   if pid != local_id and e[6] != P.PS_DEAD]
        cover = AR.build_cover(self.view.map_rows)
        windows = AR.build_windows(self.view.map_rows)
        props = AR.prop_boxes_3d(self.map_name, self.view.map_rows)
        rng = AR.weapon_stats(weapon)["range"]
        kind, _tid, dist, _zone, end3 = AR.hitscan3d(
            origin[0], origin[1], angle, pitch,
            self.view.walls, cover, targets, range_px=rng,
            windows=windows, props=props)
        return dist, kind == "player", end3

# ── panel input ──

    def handle_event(self, event, mouse_pos):
        """Handle a pygame event while the match screen owns input.

        Returns True if the event was consumed, so the caller knows not to
        pass it on to the server browser underneath.
        """
        # A closed screen is not on top of anything, so it must not claim a
        # single event. Without this guard the typed-address and Esc handling
        # below ran anyway: Esc closed (a no-op) and every printable
        # character was swallowed into ``self.address`` instead of reaching
        # the browser's chat composer and address box underneath.
        if self.mode == "closed":
            return False
        if self.mode == "reconnecting":
            if (
                (event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE)
                or (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1)
            ):
                self.leave_match()
                self.status = "Rejoin cancelled"
            return True
        if self.mode in ("hosting", "playing"): 
            if event.type == pygame.ACTIVEEVENT:
                self._focus_lost = (getattr(event, "gain", 1) == 0)
                self._sync_grab()
            elif event.type == getattr(pygame, "WINDOWFOCUSLOST", -1):
                self._focus_lost = True
                self._sync_grab()
            elif event.type == getattr(pygame, "WINDOWFOCUSGAINED", -1):
                self._focus_lost = False
                self._sync_grab()
            # Tab is hold-to-view, so it needs both edges and it needs to be
            # read before anything else can claim the key. It also has to work
            # while paused -- opening the menu with Esc and then wanting the
            # standings is the same urge, and making the player release Esc to
            # get them would be a joke.
            if event.type == pygame.KEYDOWN and event.key == pygame.K_TAB:
                self._scoreboard = True
                self._sync_grab()
                return True
            if event.type == pygame.KEYUP and event.key == pygame.K_TAB:
                self._scoreboard = False
                self._sync_grab()
                return True
            if self.paused:
                return self._pause_event(event, mouse_pos)
            # The composer owns the keyboard outright. Checked before Esc,
            # because while typing, Escape means "abandon this message" and
            # not "open the match menu".
            if self._composing:
                return self._chat_event(event)
            # Bomb Defusal Buy Menu ([B]) modal input
            if self._buy_open:
                if event.type == pygame.KEYDOWN:
                    if event.key in (pygame.K_ESCAPE, pygame.K_b):
                        self._buy_open = False
                        self._sync_grab()
                        return True
                    hk = {
                        pygame.K_1: "1", pygame.K_2: "2", pygame.K_3: "3",
                        pygame.K_4: "4", pygame.K_5: "5", pygame.K_6: "6",
                        pygame.K_7: "7", pygame.K_8: "8", pygame.K_9: "9",
                        pygame.K_F1: "F1", pygame.K_F2: "F2", pygame.K_F3: "F3",
                        pygame.K_F4: "F4", pygame.K_F5: "F5", pygame.K_F6: "F6",
                    }.get(event.key)
                    if hk is not None:
                        for item in DF.BUY_CATALOG:
                            if item["hotkey"] == hk:
                                self._request_buy(item["id"])
                                break
                    return True
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    for iid, rect in list(self._buy_rects.items()):
                        if rect.collidepoint(mouse_pos):
                            if iid == "_close":
                                self._buy_open = False
                                self._sync_grab()
                            else:
                                self._request_buy(iid)
                            return True
                    return True
                return True
            # Esc opens the in-match menu. Without this Esc did nothing
            # during a live match, so there was no way out but the window.
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self.paused = True
                self._sync_grab()
                return True
            # [L] toggles the Match Lobby overlay during live Warmup Skirmish
            if (event.type == pygame.KEYDOWN and event.key == pygame.K_l
                    and self.session_phase() == "warmup"):
                self._lobby_overlay = not self._lobby_overlay
                self._sync_grab()
                return True
            # [B] opens the Defusal Buy Menu during live/freeze play
            if (event.type == pygame.KEYDOWN and event.key == pygame.K_b
                    and not self.input_frozen()
                    and self._is_defusal()):
                self._buy_open = not self._buy_open
                self._sync_grab()
                return True
            # Enter opens the chat composer. Deliberately the only key that
            # opens it: a chat panel you can summon with any key is a chat
            # panel you summon by accident mid-fight.
            if event.type == pygame.KEYDOWN and event.key in (
                    pygame.K_RETURN, pygame.K_KP_ENTER):
                if self._chat_allowed():
                    self.toggle_chat()
                    self._sync_grab()
                return True
            # The pre-game lobby owns every input except ESC and its explicit
            # host controls. In particular, clicking/holding fire or moving
            # keys cannot leak into the game before GO.
            if self.in_match_lobby():
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    start_r = self._lobby_rects.get("start")
                    if self.mode == "hosting" and start_r is not None \
                            and start_r.collidepoint(mouse_pos):
                        self._begin_countdown()
                        return True
                    copy_r = self._wait_rects.get("copy")
                    if self.mode == "hosting" and copy_r is not None \
                            and copy_r.collidepoint(mouse_pos):
                        self._copy_room_code()
                        return True
                    # Host lobby chips (drawn by multiplayer_style): mode
                    # switch / map cycle rebuild the room in the lobby,
                    # preserving every peer socket and seat.
                    if self.mode == "hosting":
                        for _key, _rect in self._lobby_rects.items():
                            if not _rect.collidepoint(mouse_pos):
                                continue
                            if _key.startswith("mode_"):
                                _mode = _key[5:]
                                if _mode in AR.MODES and _mode != self.mode_name:
                                    _avail = AR.maps_for_mode(_mode)
                                    _map = self.map_name if self.map_name in _avail else (_avail[0] if _avail else self.map_name)
                                    self._host_reconfigure_room(
                                        _map, _mode, countdown=False)
                                return True
                            if _key == "map_cycle":
                                _avail = AR.maps_for_mode(self.mode_name)
                                if _avail:
                                    _i = _avail.index(self.map_name) if self.map_name in _avail else -1
                                    self._host_reconfigure_room(
                                        _avail[(_i + 1) % len(_avail)],
                                        self.mode_name, countdown=False)
                                return True
                    # Team controls, in two passes. The MOVE chips and the
                    # AUTO-BALANCE chip are drawn INSIDE the column rects, so a
                    # single pass would let the enclosing "join this side"
                    # target win and move the wrong player -- the host clicking
                    # a friend's MOVE button would instead re-seat the host.
                    for key, rect in self._lobby_rects.items():
                        if not rect.collidepoint(mouse_pos):
                            continue
                        if self.mode != "hosting":
                            continue
                        if key == "bot_add":
                            _mp_style.play_ui_sfx("menu_click", 0.34)
                            self._host_set_bots(+1)
                            return True
                        if key == "bot_rem":
                            _mp_style.play_ui_sfx("menu_click", 0.32)
                            self._host_set_bots(-1)
                            return True
                        if key == "warmup":
                            _mp_style.play_ui_sfx("menu_click", 0.38)
                            self._host_toggle_warmup()
                            return True
                        if key == "balance" and self.sim is not None:
                            self.sim.rebalance_teams()
                            self._publish_room_state(force=True)
                            return True
                        if key.startswith("swap_"):
                            try:
                                pid = int(key.split("_", 1)[1])
                            except (TypeError, ValueError):
                                continue
                            current = self._teams_table().get(pid)
                            if current in (AR.TEAM_IPA, AR.TEAM_KRAP):
                                self._move_player_to(
                                    pid,
                                    AR.TEAM_KRAP if current == AR.TEAM_IPA
                                    else AR.TEAM_IPA)
                            return True
                    for key, rect in self._lobby_rects.items():
                        if not key.startswith("team_"):
                            continue
                        if rect.collidepoint(mouse_pos):
                            try:
                                self.request_team(int(key.split("_", 1)[1]))
                            except (TypeError, ValueError):
                                pass
                            return True
                return True
            # Postmatch dossier owns the pointer while it is up: vote chips
            # and host actions are consumed here so a click can never leak
            # into fire/look input, and mouse-look is absorbed outright.
            if self._postmatch_rects:
                try:
                    _pm_over = bool(self._round_result()[0])
                except Exception:
                    _pm_over = False
                if _pm_over:
                    if event.type == pygame.MOUSEMOTION:
                        return True
                    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        for _key, _rect in list(self._postmatch_rects.items()):
                            if not _rect.collidepoint(mouse_pos):
                                continue
                            if _key.startswith("vote:"):
                                self.request_map_vote(_key[5:])
                                if self.mode != "hosting":
                                    self._my_map_vote = _key[5:]
                            elif _key == "rematch":
                                self.request_lobby_cmd(P.LOBBY_CMD_REMATCH)
                            elif _key == "deploy":
                                self.request_lobby_cmd(P.LOBBY_CMD_DEPLOY)
                            elif _key == "lobby":
                                self.request_lobby_cmd(P.LOBBY_CMD_LOBBY)
                            return True
                        return True
            # Countdown phase is frozen too; keep only the escape hatch.
            if self.input_frozen():
                return True
            # Direct 3D controls: relative mouse-look, RMB ADS, V perspective toggle.
            if self._direct_3d():
                # Dead Defusal spectator camera cycling on LMB / RMB
                if (self._is_defusal() and event.type == pygame.MOUSEBUTTONDOWN
                        and event.button in (1, 3)):
                    lid = self._local_slot()
                    if lid in self._down_ids():
                        self._spectate_idx += 1 if event.button == 1 else -1
                        return True
                if event.type == pygame.MOUSEMOTION:
                    if not self._focus_lost:
                        self.view.handle_mouse_rel(*event.rel)
                    return True
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    if self._focus_lost:
                        self._focus_lost = False
                        self._sync_grab()
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 3:
                    self._rmb_down = True
                    self.view.set_aiming(True)
                    return True
                if event.type == pygame.MOUSEBUTTONUP and event.button == 3:
                    self._rmb_down = False
                    self.view.set_aiming(False)
                    return True
                if event.type == pygame.KEYDOWN and event.key == pygame.K_v:
                    fp = self.view.toggle_fp()
                    self._toast = ("FIRST-PERSON VIEW" if fp else "OVER-THE-SHOULDER VIEW")
                    self._toast_left = 1.4
                    return True
            # Weapon select. The switch is a REQUEST: it rides out on the next
            # input packet and the host decides whether it happens, so a
            # client cannot equip a gun it never picked up.
            if event.type == pygame.KEYDOWN:
                if self._is_defusal():
                    slot_i = {pygame.K_1: 0, pygame.K_2: 1, pygame.K_3: 2, pygame.K_4: 3}.get(event.key)
                    if slot_i is not None:
                        carry = self._local_carry()
                        if slot_i < len(carry):
                            self._request_weapon(carry[slot_i])
                        return True
                else:
                    want = WEAPON_KEYS.get(event.key)
                    if want is not None:
                        self._request_weapon(want)
                        return True
                # Q (and the wheel) cycle through what we are actually
                # carrying, which is the switch you make under fire.
                if event.key in WEAPON_CYCLE_KEYS:
                    self._request_cycle()
                    return True
                if event.key == pygame.K_g and not getattr(event, "repeat", False):
                    if not self.waiting_for_player():
                        self._want_drop = True
                    return True
                if event.key == pygame.K_e and not getattr(event, "repeat", False):
                    if not self.waiting_for_player():
                        self._want_pickup = True
                    return True
                if event.key == pygame.K_f and not getattr(event, "repeat", False):
                    if not self.waiting_for_player():
                        ut = (self._match_state or {}).get("util") or {}
                        bag = (ut.get("inv") or {}).get(str(self._local_slot()), ())
                        if bag:
                            self._want_throw = int(bag[self._util_sel % len(bag)])
                        else:
                            self._want_throw = 255
                    return True
                if event.key == pygame.K_c and not getattr(event, "repeat", False):
                    if not self.waiting_for_player():
                        self._want_melee = True
                    return True
                if event.key == pygame.K_x and not getattr(event, "repeat", False):
                    ut = (self._match_state or {}).get("util") or {}
                    bag = (ut.get("inv") or {}).get(str(self._local_slot()), ())
                    if len(bag) > 1:
                        self._util_sel = (self._util_sel + 1) % len(bag)
                        self._say("UTILITY: %s [F]" % AR.UTIL_NAMES.get(bag[self._util_sel], "UTILITY"), 1.2)
                    return True
            if event.type == pygame.MOUSEWHEEL and event.y:
                self._request_cycle()
                return True
            # The waiting card's COPY CODE button. It only exists while the
            # host is alone, so it can never swallow a shot at a real
            # opponent -- firing is read from mouse state, not events.
            copy_r = self._wait_rects.get("copy")
            if copy_r is not None and copy_r.collidepoint(mouse_pos) \
                    and event.type == pygame.MOUSEBUTTONDOWN \
                    and event.button == 1:
                self._copy_room_code()
                return True
            # While the host is waiting, this is a lobby UI, not gameplay:
            # swallow clicks/keys other than Esc and COPY CODE so the pointer
            # stays available and no accidental shot leaks through.
            return self.waiting_for_player()
        if getattr(self, "_howto", False):
            # The guide is modal: any click or ESC closes it.
            if event.type == pygame.MOUSEBUTTONDOWN or (
                    event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE):
                self._howto = False
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            m = mouse_pos
            # Top-level HOST MATCH / JOIN MATCH tab strip
            for tkey, tr in getattr(self, "_tab_rects", {}).items():
                if tr.collidepoint(m):
                    if self.panel_tab != tkey:
                        self.panel_tab = tkey
                        self.selected_field = "address" if tkey == "join" else "name"
                        _mp_style.play_ui_sfx("menu_click", 0.36)
                    return True
            # One-click PASTE inside the ROOMCODE@TOKEN box
            paste_r = getattr(self, "_paste_rect", None)
            if paste_r is not None and paste_r.collidepoint(m):
                pasted = clipboard_text(ADDR_MAX_CHARS)
                if pasted:
                    self.address = pasted.strip()[:ADDR_MAX_CHARS]
                    self.selected_field = "address"
                    self._paste_flash_until = _now_ms() + 1400
                    self.status = "Code pasted from clipboard"
                    _mp_style.play_ui_sfx("menu_click", 0.38)
                else:
                    self.status = "Clipboard is empty"
                    _mp_style.play_ui_sfx("menu_click", 0.22)
                return True
            # Live LAN room quick-join cards on the JOIN MATCH tab
            for _idx, (lrect, laddr) in getattr(self, "_lan_join_rects", {}).items():
                if lrect.collidepoint(m):
                    self.address = laddr
                    self.selected_field = "address"
                    _mp_style.play_ui_sfx("menu_click", 0.40)
                    self.request_join()
                    return True
            howto_r = getattr(self, "_howto_rect", None)
            if howto_r is not None and howto_r.collidepoint(m):
                self._howto = True
                _mp_style.play_ui_sfx("menu_click", 0.30)
                return True
            # Field focus is resolved BEFORE the row chips, because the name
            # and address boxes are inside the panel and a click on either
            # must move the caret rather than fall through to a mode/map row
            # underneath it.
            name_r = getattr(self, "_name_rect", None)
            if name_r is not None and name_r.collidepoint(m):
                self.selected_field = "name"
                try:
                    from mobile.platform import set_text_input as _set_ti
                    _set_ti(True)
                except Exception:
                    pass
                return True
            addr_r = getattr(self, "_addr_rect", None)
            if addr_r is not None and addr_r.collidepoint(m):
                self.selected_field = "address"
                try:
                    from mobile.platform import set_text_input as _set_ti
                    _set_ti(True)
                except Exception:
                    pass
                return True
            playit_r = getattr(self, "_playit_rect", None)
            if playit_r is not None and playit_r.collidepoint(m):
                self.selected_field = "playit"
                try:
                    from mobile.platform import set_text_input as _set_ti
                    _set_ti(True)
                except Exception:
                    pass
                return True
            for i, r in getattr(self, "_mode_rects", {}).items():
                if r.collidepoint(m):
                    self.mode_name = (AR.MODE_TDM, AR.MODE_FFA, AR.MODE_DEFUSAL)[i]
                    avail = self.maps()
                    if self.map_name not in avail and avail:
                        self.map_name = avail[0]
                    self.players = min(self.players, self.max_players())
                    _mp_style.play_ui_sfx("menu_click", 0.32)
                    return True
            for i, r in getattr(self, "_map_rects", {}).items():
                if r.collidepoint(m):
                    picked = self.maps()[i]
                    if picked != self.map_name:
                        self.map_name = picked
                        _mp_style.play_ui_sfx("menu_click", 0.42)
                    # A smaller map cannot seat the count picked for the
                    # previous one, so pull it back to the new cap.
                    self.players = min(self.players, self.max_players())
                    return True
            for n, r in getattr(self, "_pl_rects", {}).items():
                if r.collidepoint(m):
                    self.players = n
                    _mp_style.play_ui_sfx("menu_click", 0.30)
                    return True
            for net, r in getattr(self, "_net_rects", {}).items():
                if r.collidepoint(m):
                    self.net_mode = net
                    _mp_style.play_ui_sfx("menu_click", 0.32)
                    if net == NET_PLAYIT and not self.playit_address:
                        self.selected_field = "playit"
                    elif self.selected_field == "playit":
                        self.selected_field = "address"
                    return True
            for tag, r in getattr(self, "_btn_rects", {}).items():
                if r.collidepoint(m):
                    _mp_style.play_ui_sfx("menu_click", 0.40)
                    if tag == 1:
                        self.request_host()
                    elif tag == 2:
                        self.request_join()
                    elif tag == 3:
                        self.close()
                    return True
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.close()
                return True
            if event.key == pygame.K_TAB:
                # Cycle fields cleanly across tabs so keyboard users can always
                # reach callsign, playit, and the room-code box.
                fields = ["name", "address"]
                if self.panel_tab == "host" and self.net_mode == NET_PLAYIT:
                    fields.insert(1, "playit")
                at = (fields.index(self.selected_field)
                      if self.selected_field in fields else -1)
                nxt = fields[(at + 1) % len(fields)]
                self.selected_field = nxt
                if nxt == "address" and self.panel_tab != "join":
                    self.panel_tab = "join"
                return True
            if self.selected_field == "name":
                return self._name_field_key(event)
            if self.selected_field == "playit":
                return self._playit_field_key(event)
            if event.key == pygame.K_BACKSPACE:
                self.address = self.address[:-1]
                return True
            if event.key == pygame.K_RETURN:
                if self.panel_tab == "host" and not self.address:
                    self.request_host()
                else:
                    self.request_join()
                return True
            # Ctrl+V (and Cmd+V on mac): a paste is not a keypress, so the
            # unicode append below never sees it. Pull the clipboard.
            if event.key == pygame.K_v and (
                    event.mod & (pygame.KMOD_CTRL | pygame.KMOD_META)):
                paste = clipboard_text(ADDR_MAX_CHARS - len(self.address))
                if paste:
                    self.address += paste
                return True
            if event.unicode and event.unicode.isprintable() \
                    and len(self.address) < ADDR_MAX_CHARS:
                self.address += event.unicode
                return True
        return False

    def _name_field_key(self, event):
        """Keyboard input for the callsign field. Returns True when consumed.

        Consumes everything, for the same reason the chat composer does: a
        stray keypress must not also fire a weapon switch or close the panel
        while the player is halfway through typing their name.

        The value is sanitized in memory on every keystroke but only WRITTEN
        on ENTER. Persisting per character would mean an fsync-per-keystroke
        (json_store.atomic_write fsyncs), which is a visible hitch in a
        panel that redraws every frame.
        """
        if event.key == pygame.K_RETURN:
            self._commit_name(save=True)
            self.selected_field = "address"
            return True
        if event.key == pygame.K_BACKSPACE:
            self.player_name = self.player_name[:-1]
            self._commit_name(save=False)
            return True
        if event.key == pygame.K_v and (
                event.mod & (pygame.KMOD_CTRL | pygame.KMOD_META)):
            paste = clipboard_text(NAME_CHARS - len(self.player_name))
            if paste:
                self.player_name = paste
                self._commit_name(save=False)
            return True
        if event.unicode and event.unicode.isprintable() \
                and len(self.player_name) < NAME_CHARS:
            self.player_name += event.unicode
            self._commit_name(save=False)
            return True
        return True

    def _playit_field_key(self, event):
        """Typing into the playit.gg address field; ENTER hosts."""
        if event.key == pygame.K_RETURN:
            self.request_host()
            return True
        if event.key == pygame.K_BACKSPACE:
            self.playit_address = self.playit_address[:-1]
            return True
        if event.key == pygame.K_v and (
                event.mod & (pygame.KMOD_CTRL | pygame.KMOD_META)):
            paste = clipboard_text(128 - len(self.playit_address))
            if paste:
                self.playit_address += paste
            return True
        if event.unicode and event.unicode.isprintable() \
                and len(self.playit_address) < 128:
            self.playit_address += event.unicode
        return True

    def _commit_name(self, save=True):
        """Sanitize the typed callsign, and remember it.

        The in-memory clamp happens every time so the field can never hold
        something the protocol would later cut -- a name that looks longer in
        the box than it is over your head is its own small lie.
        """
        self.player_name = P.sanitize_name(self.player_name, "") or ""
        if save:
            settings_store.set_player_name(self.player_name)

    def _chat_allowed(self):
        """Whether chat may be opened right now.

        Anywhere in a match or its lobby, including while the round is over.
        There is no reason to withhold a text channel from people who are
        looking at the same results screen, and a rule that switches chat off
        at a phase boundary is a rule somebody will read as a bug.
        """
        return self.mode in ("hosting", "playing")

    def _pause_event(self, event, mouse_pos):
        """Input for the in-match menu. Returns True when consumed."""
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.paused = False
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            copy_r = self._pause_rects.get("copy")
            resume = self._pause_rects.get("resume")
            leave = self._pause_rects.get("leave")
            kick = self._pause_rects.get("kick")
            if copy_r is not None and copy_r.collidepoint(mouse_pos):
                self._copy_room_code()   # stay paused so it can be pasted
                return True
            if resume is not None and resume.collidepoint(mouse_pos):
                self.paused = False
                return True
            if kick is not None and kick.collidepoint(mouse_pos):
                # Stay paused: the player has to see the result, and unpausing
                # straight after everybody left would drop them into an empty
                # live room with no explanation.
                self.kick_players()
                return True
            if leave is not None and leave.collidepoint(mouse_pos):
                self.paused = False
                self.close()
                return True
            return True     # swallow clicks so the frozen match never fires
        return False

    # ── drawing ──

    def draw(self, surface):
        """Draw whichever of the three things we currently are."""
        if self.mode == "hosting" or self.mode == "playing":
            self._draw_match(surface)
        elif self.mode == "reconnecting":
            self._draw_reconnecting(surface)
        elif self.mode == "panel":
            self.draw_panel(surface)

    def _draw_reconnecting(self, surface):
        """A calm, explicit screen while automatic rejoin attempts run."""
        w, h = surface.get_size()
        surface.fill((8, 8, 10))
        pw, ph = min(620, w - 32), 230
        x, y = (w - pw) // 2, (h - ph) // 2
        panel = pygame.Rect(x, y, pw, ph)
        pygame.draw.rect(surface, C_PANEL_BG, panel)
        pygame.draw.rect(surface, C_ACCENT, (x, y, pw, 3))
        pygame.draw.rect(surface, C_PANEL_EDGE, panel, 1)
        remaining = max(0, int(self._reconnect_deadline - time.monotonic()))
        self._blit(surface, w // 2, "TRYING TO REJOIN THE MATCH", y + 34,
                   25, C_ACCENT, center=True, mono=True, bold=True)
        self._blit(surface, w // 2,
                   "The connection dropped. Trying again automatically.",
                   y + 82, 16, C_TEXT, center=True)
        self._blit(surface, w // 2,
                   "We are holding your place and score for a short time.",
                   y + 112, 14, C_DIM, center=True)
        self._blit(surface, w // 2,
                   "ATTEMPT %d  ·  %ds LEFT" %
                   (self._reconnect_attempts + 1, remaining),
                   y + 151, 13, C_CYAN, center=True, mono=True)
        self._blit(surface, w // 2, "PRESS ESC TO STOP TRYING", y + 190,
                   13, C_DIM, center=True, mono=True)

    def _hud_kwargs(self, local_id, world):
        """Everything the HUD needs that does not come from entity positions.

        The host owns the scoreboard, the clock and the pickup timers, so the
        client renders whatever it was last told rather than deriving a rule
        the host already decided.
        """
        st = self._match_state or {}
        if self.sim is not None:
            # Host: read the sim directly, no packet round trip. Guarded
            # because tests and the panel-preview tools substitute a stub sim
            # that only answers what they render; a HUD that raises there
            # would take the whole frame down.
            state_fn = getattr(self.sim, "match_state", None)
            if callable(state_fn):
                state = state_fn()
                sb_fn = getattr(self.sim, "scoreboard", None)
                state["scoreboard"] = sb_fn() if callable(sb_fn) else ()
                st = state
        me = world.get(local_id)
        self.view._host_tick = int(getattr(self.sim, "tick", 0)
                                   or (getattr(self.sess, "tick", 0)
                                       if self.sess else 0) or 0)
        ammo = None
        reserve = None
        armour = 0
        weapon = me[7] if me is not None else None
        # Host: authoritative, straight from the sim.
        sim_players = getattr(self.sim, "players", None) or {}
        local = sim_players.get(local_id) if isinstance(sim_players, dict) \
            else None
        if local is not None:
            ammo = local.get("ammo")
            reserve = AR._weapon_reserve(local, local.get("weapon", AR.DEFAULT_WEAPON))
            armour = local.get("armour", 0)
        elif self.sim is None:
            # Client: the snapshot carries the weapon but not the magazine
            # count, so the HUD reads the last count the host reported. One
            # snapshot of lag on a number that is otherwise invisible is a
            # fair trade for widening the entity for every player.
            ammo = (st.get("ammo") or {}).get(str(local_id))
            reserve = (st.get("reserve") or {}).get(str(local_id))
            armour = (st.get("armour") or {}).get(str(local_id), 0)
        df = st.get("defusal")
        if self.sim is None and isinstance(df, dict):
            df = dict(df)
            act = self._df_act_client
            if act is not None:
                df["act_p"] = act["pid"]
                df["act_k"] = act["kind"]
                df["act_u"] = round(float(act["u"]), 4)
            else:
                df["act_p"] = -1
                df["act_k"] = ""
                df["act_u"] = 0.0
        buy_can = False
        spec_id = None
        spec_name = None
        if df and st.get("mode", self.mode_name) == AR.MODE_DEFUSAL:
            if self.sim is not None and self.sim.defusal is not None:
                buy_can = self.sim.defusal.can_buy(self.sim, local_id)
            else:
                buy_can = bool(df.get("buy")) and (local_id not in self._down_ids())
            if local_id in self._down_ids():
                my_team = (st.get("teams") or {}).get(str(local_id))
                alive_mates = [
                    pid for pid, ent in sorted((world or {}).items())
                    if pid != local_id and ent[6] != P.PS_DEAD
                    and (st.get("teams") or {}).get(str(pid)) == my_team
                ]
                if not alive_mates:
                    alive_mates = [
                        pid for pid, ent in sorted((world or {}).items())
                        if pid != local_id and ent[6] != P.PS_DEAD
                    ]
                if alive_mates:
                    spec_id = alive_mates[self._spectate_idx % len(alive_mates)]
                    spec_name = self.name_of(spec_id)
        if not buy_can and self._buy_open and df and df.get("phase") not in ("freeze",):
            pass
        return {
            "mode": st.get("mode", self.mode_name),
            "clock": st.get("clock"),
            "score_limit": st.get("score_limit"),
            "phase": (self._session_phase if self.sim is not None
                      else st.get("session_phase", "playing")),
            "overtime": bool(st.get("overtime") or st.get("phase") == "overtime"),
            "assists": st.get("assists"),
            "streaks": st.get("streaks"),
            "team_scores": (st.get("team_scores")
                            if st.get("mode") in (AR.MODE_TDM, AR.MODE_DEFUSAL)
                            else None),
            # Postmatch aftermath state for the 3D camera + reticle/viewmodel
            # suppression. Computed from the same shared outcome edge the
            # dossier and grab logic use, never a second guess.
            "postmatch": bool(self._round_result()[0]),
            "winner": st.get("winner"),
            "killfeed": self._killfeed,
            "pickups": st.get("pickups"),
            # Only ever non-empty for a player who is actually waiting. The
            # view reads the local slot for its plate and draws everyone else's
            # above their corpse, so a match full of dead players stays legible
            # without a screen full of cards.
            "respawn": self._respawn,
            "respawn_killer": self._last_killer,
            "death_recap": getattr(self, "_death_recap", None),
            "util_state": st.get("util"),
            "util_sel": int(getattr(self, "_util_sel", 0)),
            "local_weapon": weapon,
            "local_ammo": ammo,
            "local_reserve": reserve,
            "local_armour": armour,
            # What we are CARRYING, not just what we are holding: the HUD
            # greys out the keys that would be refused, which is what makes
            # switching discoverable at all.
            "local_carry": self._local_carry(),
            "defusal": df,
            "buy_open": self._buy_open,
            "buy_can": buy_can,
            "spectate_id": spec_id,
            "spectate_name": spec_name,
        }

    def _round_result(self):
        """(over, winner): the round outcome, for the host AND for clients.

        The host reads its own sim; a client has no sim and reads the host's
        last match-state packet instead (``winner`` plus the ``live`` →
        ``intermission`` phase edge). Before this only the host branch of
        _draw_match checked anything, so the win screen only ever appeared
        for the host while every client kept playing a finished round.
        """
        st = self._match_state or {}
        winner = st.get("winner")
        if self.sim is not None:
            if getattr(self.sim, "finished", False):
                return True, winner
            return False, winner
        if winner is not None:
            return True, winner
        if st.get("phase") == "intermission":
            return True, None
        return False, None

    def _credit_round_result(self):
        """Bank the round's Acaribucks, exactly once, and latch the number.

        Runs on the same edge as the round-end sting because that edge is
        already the one place in the file that fires precisely once per round
        on a host AND on a client.

        The amount is derived here from the host's published board rather than
        sent as a figure, and that is the load-bearing choice: this
        architecture has no trusted server, so a host that announces "you
        earned 40" is a host that can pay its opponents zero.

        What this does NOT protect against, said out loud rather than left as
        a surprise: hosting private matches and editing profile.json by hand.
        Both need relay-side identity to close, which the multiplayer roadmap
        lists as unbuilt work in its own right. What IS closed: two credits for
        one round, credit for kills the host never scored, and an unbounded
        balance.
        """
        st = self._match_state or {}
        local_id = self.sess.local_id if self.sess is not None else 0
        _bd = AR.payout_breakdown(
            st.get("mode"), st.get("scoreboard") or (), st.get("winner"),
            local_id, st.get("teams") or {}, st.get("team_scores") or {},
            st.get("score_limit") or AR.SCORE_LIMIT)
        amount, kills, place, won = (
            _bd["amount"], _bd["kills"], _bd["place"], _bd["won"])
        self._last_payout_breakdown = _bd
        # Match token, round number, our slot, our kills. Identical on host and
        # client for the same round, and different for every round.
        try:
            round_no = int(st.get("round") or 0)
        except (TypeError, ValueError):
            round_no = 0
        key = "%s:%d:%d:%d" % (st.get("match_id") or "-", round_no,
                               local_id, kills)
        if profile_store.credit_round(key, amount):
            self._last_payout = (amount, kills, place, won)
        else:
            # Either already banked or the write failed. Either way, showing a
            # number here would promise money that is not in the wallet.
            self._last_payout = None
            self._last_payout_breakdown = None

    def _round_end_title(self, winner):
        """(title, color, subtitle): personalized VICTORY/DEFEAT card text.

        FFA names the winning player; TDM names the winning side (from the
        host's team_scores, since ``winner`` itself is the final killer's
        slot, not a team). A clock timeout with no winner is a draw.
        """
        local_id = self.sess.local_id if self.sess is not None else 0
        st = self._match_state or {}
        mode = st.get("mode", self.mode_name)
        if mode in (AR.MODE_TDM, AR.MODE_DEFUSAL):
            scores = st.get("team_scores") or {}
            try:
                a = int(scores.get("0", scores.get(0, 0)))
            except (TypeError, ValueError):
                a = 0
            try:
                b = int(scores.get("1", scores.get(1, 0)))
            except (TypeError, ValueError):
                b = 0
            if a == b:
                return "DRAW", (170, 180, 200), "IPA %d : %d KRAP" % (a, b)
            won_team = AR.TEAM_IPA if a > b else AR.TEAM_KRAP
            my_team = None
            if self.sim is not None:
                my_team = self.sim.rules.team_of(local_id)
            else:
                teams = st.get("teams") or {}
                raw = teams.get(str(local_id), teams.get(local_id))
                try:
                    my_team = int(raw) if raw is not None else None
                except (TypeError, ValueError):
                    my_team = None
            won = (my_team == won_team)
            name = AR.TEAM_NAMES.get(won_team, "TEAM")
            color = (120, 220, 150) if won else (255, 96, 96)
            title = "VICTORY" if won else "DEFEAT"
            return title, color, "%s WINS  ·  IPA %d : %d KRAP" % (name, a, b)
        if winner is None:
            return "DRAW", (170, 180, 200), "TIME  ·  NOBODY TAKES THE ROUND"
        won = (winner == local_id)
        color = (120, 220, 150) if won else (255, 96, 96)
        title = "VICTORY" if won else "DEFEAT"
        return title, color, "%s WINS THE ROUND" % self.name_of(winner).upper()

    def _draw_round_end(self, surface, winner):
        """Postmatch dossier over the live aftermath (delegates rendering).

        Kept as the entry point so existing direct callers/tests keep
        working: title/subtitle still come from _round_end_title, and the
        drawing (final beat, ledger, votes, host actions) lives in
        ui.mp_postmatch, which returns the click rects stored here.
        """
        title, color, subtitle = self._round_end_title(winner)
        st = dict(self._match_state or {})
        now = time.monotonic()
        since = getattr(self, "_postmatch_since", 0.0) or 0.0
        if not since:
            since = now
            self._postmatch_since = now
        age = max(0.0, now - since)
        reduced = False
        try:
            from core.state import STATE as _STATE
            reduced = bool(getattr(_STATE, "reduced_motion", False))
        except Exception:
            pass
        # Intermission seconds for the dossier header, from the host clock.
        left = None
        try:
            if st.get("phase") == "intermission" and st.get("clock") is not None:
                left = int(st["clock"]) // 60
        except (TypeError, ValueError):
            left = None
        my_vote = ""
        if self.mode == "hosting":
            my_vote = getattr(self, "_map_votes", {}).get(
                self._local_slot(), "")
            votes = _postmatch.tally_votes(
                getattr(self, "_map_votes", {}),
                AR.maps_for_mode(self.mode_name))
        else:
            my_vote = getattr(self, "_my_map_vote", "")
            votes = st.get("map_votes") or {}
        cands = st.get("vote_maps") or AR.maps_for_mode(self.mode_name)
        self._postmatch_rects = _postmatch.draw_postmatch(
            surface, st, title=title, subtitle=subtitle, title_color=color,
            age_s=age, reduced_motion=reduced,
            local_id=self._local_slot(), payout=getattr(self, "_last_payout", None),
            breakdown=getattr(self, "_last_payout_breakdown", None),
            map_votes=votes, vote_candidates=cands, my_vote=my_vote,
            is_host=(self.mode == "hosting"), intermission_left=left)
        return self._postmatch_rects

    def _dossier_open(self):
        """True while the postmatch dossier is up (callout/confirm hidden)."""
        try:
            return bool(self._round_result()[0])
        except Exception:
            return False

    def _draw_connection_card(self, surface):
        """Whisper-quiet top-right telemetry pill + combat callouts/kill confirm."""
        from ui import mp_hud as _mphud
        pill_txt, quality, _full = self._connection_summary()
        accent = {
            "good": (95, 212, 142),
            "fair": (240, 184, 72),
            "poor": (238, 102, 86),
            "unknown": (148, 160, 174),
        }.get(quality, (148, 160, 174))
        if not self.in_match_lobby():
            _mphud.draw_telemetry_pill(surface, text=pill_txt, dot_col=accent)
            if self.session_phase() == "warmup":
                _mphud.draw_warmup_banner(surface, is_host=(self.mode == "hosting"))
            if not self._dossier_open() and not self.paused:
                _mphud.draw_combat_callout(surface, getattr(self, "_callout", None))
                _mphud.draw_kill_confirm(surface, getattr(self, "_kill_confirm", None))

    def _connection_summary(self):
        """Return ``(compact_pill, quality, full_scoreboard_footer)``."""
        if self.sim is not None:
            count = max(len(self.peers) + 1, len(self.sim.players or {}))
            udp_ready = getattr(self, "udp_srv", None) is not None
            n_peers = len(self.peers)
            udp_peers = sum(1 for p in self.peers if getattr(p, "udp_ready", False))
            if n_peers > 0:
                if udp_peers == n_peers:
                    quality, route = "good", "P2P UDP DIRECT"
                elif udp_peers > 0:
                    quality, route = "fair", "UDP %d / TCP %d" % (udp_peers, n_peers - udp_peers)
                else:
                    now_c = time.monotonic()
                    punching = any(now_c < getattr(p, "udp_punch_until", 0.0)
                                   for p in self.peers)
                    if punching:
                        quality, route = "fair", "PUNCHING UDP..."
                    else:
                        quality, route = "poor", "TCP RELAY"
            elif getattr(self, "_network_check_pending", False) or getattr(self, "_tunnel_pending", False):
                quality, route = "unknown", "ROUTING..."
            elif getattr(self, "_lan_only", False):
                quality = "good" if udp_ready else "fair"
                route = "LAN UDP" if udp_ready else "LAN TCP"
            elif getattr(self, "_hamachi_active", False):
                quality, route = "good", "HAMACHI"
            elif getattr(self, "_playit_active", False):
                quality, route = "good", "PLAYIT"
            elif getattr(self, "_tunnel_active", False):
                quality, route = "fair", "RELAY + UDP"
            elif getattr(self, "forwarded", False) and getattr(self, "_port_verified", None) is False:
                quality, route = "fair", "PORT UNVERIFIED"
            elif getattr(self, "forwarded", False):
                quality = "good" if udp_ready else "fair"
                route = "PUBLIC UDP" if udp_ready else "PUBLIC TCP"
            else:
                quality, route = "poor", "LAN ONLY"
            pill = "HOST · %s · %d/%d" % (route, count, self.players)
            full = "HOST  ·  %s  ·  PLAYERS %d/%d" % (route, count, self.players)
            return pill, quality, full
        stats = self.net_telemetry.stats()
        udp_live = bool(getattr(self, "_udp_active", False))
        quality = stats.get("quality", "unknown")
        if not udp_live and quality == "good":
            quality = "fair"
        ping = stats.get("rtt_ms")
        ping_txt = "--ms" if ping is None else "%dms" % int(ping)
        kind = "UDP" if udp_live else "TCP"
        jitter = stats.get("jitter_ms")
        jit_txt = "--" if jitter is None else "%dms" % int(jitter)
        pill = "%s · %s" % (kind, ping_txt)
        full = "%s  ·  PING %s  ·  JITTER %s  ·  GAPS %d" % (
            "P2P UDP" if udp_live else "TCP RELAY",
            ping_txt, jit_txt, stats.get("snapshot_gaps", 0))
        return pill, quality, full

    def _draw_match(self, surface):
        # Our own slot. The host is always 0; a client learns its slot from
        # the host's assign packet, so colour/tags and (on the client) the
        # shot trace use the right entity.
        local_id = self.sess.local_id if self.sess is not None else 0
        if self.sim is not None:
            world = dict((e[0], e) for e in self.sess.world)
            # The host needs the same HUD kwargs as a client. It used to draw
            # with defaults only, so the host's own frame labelled a TDM match
            # "FFA", showed no team scores and no loadout -- the host was the
            # one player who could not see the rules of the match they were
            # running.
            self.view.draw(surface, world, local_id, self.sim.scoreboard(),
                           **self._hud_kwargs(local_id, world))
        else:
            world = self.sess.sample_world() or {}
            # Draw our own character from the PREDICTED position, not the
            # interpolated snapshot. Remote players keep interpolating -- that
            # is correct for them, they have no input to predict -- but the
            # local player must be drawn at the position the player just
            # asked for, which is the entire point of predicting.
            if self._pred is not None and self._pred.seeded:
                mine = world.get(local_id)
                if mine is not None:
                    world = dict(world)
                    mine = list(mine)
                    mine[2] = self._pred.x
                    mine[3] = self._pred.y
                    mine[4] = self._pred.angle
                    world[local_id] = tuple(mine)
            self.view.draw(surface, world, local_id, self._match_state
                            .get("scoreboard", ()),
                            **self._hud_kwargs(local_id, world))
        self._draw_connection_card(surface)
        # The round-end sting + card fire on the shared outcome, on the edge.
        # They used to key off sim.finished inside the host branch only, so
        # clients (sim is None) never saw or heard the result. Checking the
        # flag every frame and playing on it would be a 5-second siren.
        round_over, round_winner = self._round_result()
        if round_over and not self._round_end_played:
            self._round_end_played = True
            self._postmatch_since = time.monotonic()
            if self.view is not None:
                _title = self._round_end_title(round_winner)[0]
                self.view.on_round_end(
                    True if _title == "VICTORY" else
                    False if _title == "DEFEAT" else None)
            # The payout rides this same edge. It is once per round by
            # construction, and profile_store.credit_round() refuses a key it
            # has already banked, so a card that lingers for five seconds pays
            # once and a client that redraws the round pays nothing.
            self._credit_round_result()
        elif not round_over:
            self._round_end_played = False
            self._postmatch_since = 0.0
            self._postmatch_rects = {}
            self._last_payout_breakdown = None
            # Cleared with the round, not with the match: the next round has to
            # earn its own line on the card.
            self._last_payout = None
        round_card_up = bool(round_over) and not self.in_match_lobby()
        # Cleared unconditionally, then repopulated only while the card is up.
        # Leaving the old rect in place meant that after a friend joined, a
        # click on the spot where COPY CODE used to be silently copied to the
        # clipboard instead of firing -- the button was invisible but live.
        self._wait_rects = {}
        # The whole pre-game room is a lobby: every joiner sees the same
        # roster and waits for the host. It disappears only when the host's
        # explicit countdown begins.
        self._lobby_rects = {}
        if self.in_match_lobby():
            self._draw_waiting(surface)
        # A note that has to be seen without opening a menu: a switch the
        # host refused, or the session ending underneath us.
        if self._toast and self._toast_left > 0:
            self._blit(surface, surface.get_width() // 2, self._toast,
                       surface.get_height() - 78, 15, C_ACCENT,
                       center=True, mono=True, bold=True)
        # The round-over card sits above the world/HUD but below chat, so a
        # conversation stays readable through the intermission. The pause
        # card stays on top of everything.
        if round_card_up:
            self._draw_round_end(surface, round_winner)
        if self._buy_open and not self.paused and not self.in_match_lobby() and self._is_defusal():
            lid = self._local_slot()
            st_now = (self.sim.match_state() if self.sim is not None else (self._match_state or {}))
            df_now = st_now.get("defusal")
            if isinstance(df_now, dict):
                df_now = dict(df_now)
                df_now["_util_inv"] = (st_now.get("util") or {}).get("inv") or {}
            lteam = self._teams_table().get(lid, 0)
            larm = (self.sim.players.get(lid, {}).get("armour", 0)
                    if self.sim is not None else int((st_now.get("armour") or {}).get(str(lid), 0)))
            bcan = (self.sim.defusal.can_buy(self.sim, lid)
                    if (self.sim is not None and self.sim.defusal is not None)
                    else bool((df_now or {}).get("buy")))
            self._buy_rects = _dfui.draw_buy_menu(
                surface, df_now, lid, lteam, self._local_carry(), larm, bcan,
            )
        else:
            self._buy_rects = {}
        if self.paused:
            self._draw_pause(surface)
        # Tab last, above even the pause card: it was asked for on purpose, and
        # while paused nothing else is competing for the view. Hidden before the
        # round starts, where there is no scoreboard yet and the overlay would
        # only cover the room code a joiner is trying to read.
        if self._scoreboard and (self.paused or not self.input_frozen()):
            self._draw_scoreboard(surface)
        # The chat panel sits above the loadout but below the pause card, so
        # a message you typed is still readable behind the menu.
        self._draw_chat(surface)
        # Last thing on top of the frame: the intro fade + countdown. Skipped
        # while paused so it never fights the pause card.
        self._draw_intro(surface)

    def _copy_room_code(self):
        """Put the room code or public address on the clipboard, best effort."""
        if not self.room_code_ready():
            self.status = "network address is still being checked"
            return
        if not self.room_code:
            return
        try:
            if pygame.scrap.get_init() or pygame.scrap.init():
                pygame.scrap.put(pygame.SCRAP_TEXT,
                                 self.share_code().encode("ascii"))
                self.status = "room code copied"
                return
        except Exception:
            pass
        self.status = "copy unavailable - read the code aloud"

    def _forward_status(self):
        """One honest line about whether this code reaches the internet.

        Shared by the waiting card and the pause menu. When these were two
        separate inline blocks they could drift, and the host would be told
        the code was fine in one place and unusable in the other.
        """
        if self._lan_only:
            return ("LAN mode - direct UDP; players must be on your network.",
                    (120, 220, 150))
        if self._hamachi_active:
            if tcp_tunnel.is_android_runtime():
                return ("Overlay network ready - direct peer connection.",
                        (120, 220, 150))
            return ("Hamachi ready - same network; allow game in Windows Firewall.",
                    (120, 220, 150))
        if self._playit_active:
            if tcp_tunnel.is_android_runtime():
                return ("External playit.gg TCP+UDP endpoint active.",
                        (120, 220, 150))
            return ("playit.gg TCP+UDP tunnel - keep the playit agent running.",
                    (120, 220, 150))
        if self._tunnel_active:
            try:
                port = self.srv.getsockname()[1]
            except (AttributeError, OSError):
                port = DEFAULT_PORT
            return ("Relay active (port %d blocked) - upgrades to P2P UDP on join; or pick PLAYIT.GG."
                    % port, (240, 200, 80))
        if self.forwarded and self._port_verified is False:
            return ("Router mapped (unverified) - if friends time out, check firewall or use PLAYIT.GG.",
                    (240, 200, 80))
        if self.forwarded and getattr(self, "_udp_public_ok", None) is False:
            return ("Friends can join, but slower - PLAYIT.GG may be faster.",
                    (240, 200, 80))
        if self.forwarded:
            if self._port_verified is True:
                return ("Internet ready (port verified) - send the code to your friends.",
                        (120, 220, 150))
            return ("Internet ready - send the code to your friends.",
                    (120, 220, 150))
        if self._tunnel_pending:
            return ("Direct port blocked; opening automatic relay tunnel...",
                    (240, 200, 80))
        if self.forward_note:
            if tcp_tunnel.is_android_runtime():
                if "tunnel lost" in self.forward_note:
                    return ("Internet tunnel lost - LAN only; leave and host again.",
                            (240, 200, 80))
                if "unreachable from the internet" in self.forward_note or "Double NAT" in self.forward_note:
                    return ("Same network only - port blocked (CGNAT/Double NAT); WAN relays are PC-only.",
                            (255, 110, 96))
                return ("Same network only - WAN relays are desktop-only; use LAN/hotspot or UPnP.",
                        (240, 200, 80))
            if "unreachable from the internet" in self.forward_note or "Double NAT" in self.forward_note:
                return ("Same network only - port blocked (Double NAT/firewall) & relay failed; use PLAYIT.GG or Hamachi/Tailscale.",
                        (255, 110, 96))
            if "8013" in self.forward_note:
                return ("Same network only - relay failed; try PLAYIT.GG or Hamachi/Tailscale.",
                        (240, 200, 80))
            if "9009" in self.forward_note:
                return ("LAN only - ngrok proxy_url needs a paid plan.",
                        (240, 200, 80))
            if "tunnel lost" in self.forward_note:
                return ("Internet tunnel lost - LAN only; leave and host again.",
                        (240, 200, 80))
            if "bore was not found" in self.forward_note:
                return ("Same network only - relay failed; try PLAYIT.GG or Hamachi/Tailscale.",
                        (240, 200, 80))
            if "cloudflared is not installed" in self.forward_note:
                return ("Same network only - relay failed; try PLAYIT.GG or Hamachi/Tailscale.",
                        (240, 200, 80))
            return ("Same network only - relay failed; try PLAYIT.GG or Hamachi/Tailscale.",
                    (240, 200, 80))
        return ("Checking how friends can reach you over the internet...", C_DIM)

    def _stop_lan_broadcast(self):
        if self._lan_broadcaster is not None:
            self._lan_broadcaster.close()
            self._lan_broadcaster = None

    def _tick_lan_broadcast(self):
        """Advertise this hosted room on LAN strictly while open in lobby."""
        if (self.mode == "hosting" and self.srv is not None
                and self._session_phase == "lobby" and self._allow_lan_broadcast):
            if self._lan_broadcaster is None:
                self._lan_broadcaster = _disc.LanRoomBroadcaster()
            try:
                port = self.srv.getsockname()[1]
            except OSError:
                port = DEFAULT_PORT
            host_nick = self.player_name or "OPERATOR"
            self._lan_broadcaster.tick(
                name="%s // %s" % (AR.map_title(self.map_name), host_nick.upper()),
                host_nick=host_nick,
                map_name=self.map_name,
                mode_name=self.mode_name,
                cur=len(self.peers) + 1,
                max_p=self.players,
                port=port,
                token=self.join_token,
                code=self.share_code() if self.room_code_ready() else "",
                machine=self._machine_tag,
                phase=self._session_phase,
            )
        else:
            self._stop_lan_broadcast()

    def _draw_waiting(self, surface):
        """Shared frozen lobby. Host authorization remains in handle_event."""
        self._tick_lan_broadcast()
        _mp_style.draw_lobby(self, surface, pygame.Rect(PANEL_X, PANEL_Y, PANEL_W, PANEL_H))

    def _draw_team_board(self, surface, board, roster, teams, my_slot, host):
        """Presentation-only team slots using existing move/join click keys."""
        _mp_style.draw_teams(self, surface, board, roster, teams, my_slot, host)

    def _draw_intro(self, surface):
        """Host-synchronized fade + GET READY countdown over a frozen match.

        The host has already stopped all simulation and input. Clients follow
        its countdown timer and remain locally frozen until the host publishes
        session_phase=playing. The black eases away while 3 / 2 / 1 / GO runs;
        no movement, shots, weapon changes, or simulation ticks happen beneath
        it.
        """
        if self._intro_left <= 0.0 or self.paused:
            return
        w, h = surface.get_width(), surface.get_height()
        cx, cy = w // 2, h // 2
        # elapsed runs 0 -> INTRO_SECONDS as _intro_left runs INTRO_SECONDS -> 0.
        elapsed = INTRO_SECONDS - self._intro_left

        # Fade from black, easing out over the first ~70% of the intro.
        frac = max(0.0, 1.0 - elapsed / (INTRO_SECONDS * 0.7))
        alpha = int(255 * frac * frac)
        if alpha > 0:
            if self._intro_black is None or \
                    self._intro_black.get_size() != (w, h):
                self._intro_black = pygame.Surface((w, h))
                self._intro_black.fill((0, 0, 0))
            self._intro_black.set_alpha(min(255, alpha))
            surface.blit(self._intro_black, (0, 0))

        # The text eases in just after the black starts lifting, and out
        # again right at the end so it never just blinks off.
        a_in = min(1.0, max(0.0, (elapsed - 0.15) / 0.35))
        a_out = min(1.0, max(0.0, self._intro_left / 0.4))
        ta = int(255 * a_in * a_out)
        if ta <= 0:
            return

        idx = min(3, int(elapsed / INTRO_STEP))
        num = ("3", "2", "1", "GO")[idx]
        p = (elapsed - idx * INTRO_STEP) / INTRO_STEP     # 0..1 within a beat

        # A soft scrim so the countdown survives a bright arena floor.
        if self._intro_plate is None or \
                self._intro_plate.get_size() != (w, 168):
            self._intro_plate = pygame.Surface((w, 168), pygame.SRCALPHA)
            pygame.draw.rect(self._intro_plate, (6, 7, 9, 170), (0, 0, w, 168))
        self._intro_plate.set_alpha(ta)
        surface.blit(self._intro_plate, (0, cy - 84))

        title = self._font(19, bold=True, mono=True).render(
            _T("match_screen.get_ready"), True, C_ACCENT)
        title.set_alpha(ta)
        surface.blit(title, (cx - title.get_width() // 2, cy - 66))

        # Each beat pops in large and settles, which reads as a pulse rather
        # than a static slide of digits. Rendered once at a fixed size and
        # scaled, so the pop never bloats the shared font cache.
        big = self._font(84, bold=True).render(num, True, (245, 248, 255))
        scale = 1.0 + 0.32 * max(0.0, 1.0 - p * 1.35)
        if scale > 1.02:
            big = pygame.transform.smoothscale(
                big, (max(1, int(big.get_width() * scale)),
                      max(1, int(big.get_height() * scale))))
        big.set_alpha(ta)
        surface.blit(big, (cx - big.get_width() // 2,
                           cy - big.get_height() // 2 + 12))

    def _draw_pause(self, surface):
        """In-match menu, styled to match the single-player pause.

        Framed terminal panel: corner ticks, a classification banner, an
        Impact-style "PAUSED" title and an orange accent bar - the same
        language as ui/system.draw_pause_menu(), so pausing in a match does
        not look like a different program bolted on. Networking keeps
        running underneath; this only stops the local player acting (see
        update()).

        It also carries the FULL standings table. The in-match HUD strip can
        only afford one row -- with a name on it, a six-row rank column would
        not fit in the 30px bar without drawing over the mode dossier and the
        clock -- so this is where a player goes to read the table, and it is
        the natural place: they opened a menu to look.
        """
        w, h = surface.get_width(), surface.get_height()
        dim = pygame.Surface((w, h), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 200))
        surface.blit(dim, (0, 0))
        # Height is derived from the content, and every y below is derived
        # from the SAME constants, because guessing one of the two is how a
        # hand-sized card ends up with its buttons hanging off the bottom on
        # an eight-player map (which is exactly what the first version of this
        # did -- a fixed 452px card plus a standings block that grew).
        _STAND_TOP = 322            # STANDINGS header, measured from py
        _STAND_ROW = 17
        _STAND_HEAD = 18            # header -> first row
        _BTN_GAP = 14               # last row -> first button
        _BTN_H = 42
        _BUTTONS_H = 132            # RESUME + LEAVE + REMOVE
        _CARD_PAD = 28              # below the last button
        pw = 480
        _rows = self.standings()
        ph = (_STAND_TOP + _STAND_HEAD + len(_rows) * _STAND_ROW
              + _BTN_GAP + _BUTTONS_H + _CARD_PAD)
        px = (w - pw) // 2
        # Clamped for the same reason the entry panel is: content does not get
        # a vote from the window height, and an eight-player table on a short
        # window should slide up rather than lose its buttons off-screen.
        py = max(8, (h - ph) // 2)
        px, py = (w - pw) // 2, (h - ph) // 2
        panel = pygame.Rect(px, py, pw, ph)
        pygame.draw.rect(surface, C_PANEL_BG, panel)
        pygame.draw.rect(surface, C_ACCENT, (px, py, pw, 3))
        pygame.draw.rect(surface, C_ACCENT, panel, 2)
        pygame.draw.rect(surface, (90, 50, 20), panel.inflate(-4, -4), 1)
        # Corner ticks, matching the main menu / single-player pause.
        for cx, cy in ((px + 10, py + 10), (px + pw - 10, py + 10),
                       (px + 10, py + ph - 10), (px + pw - 10, py + ph - 10)):
            dx = 1 if cx < px + pw // 2 else -1
            dy = 1 if cy < py + ph // 2 else -1
            pygame.draw.line(surface, C_ACCENT, (cx, cy), (cx + dx * 16, cy), 2)
            pygame.draw.line(surface, C_ACCENT, (cx, cy), (cx, cy + dy * 16), 2)
        # Classification banner.
        by = py + 20
        pygame.draw.line(surface, C_ACCENT, (px + 26, by), (px + pw - 26, by), 1)
        pygame.draw.line(surface, C_ACCENT, (px + 26, by + 18),
                         (px + pw - 26, by + 18), 1)
        self._blit(surface, px + pw // 2,
                   "// KRAPNET TERMINAL - MATCH SUSPENDED //",
                   by + 4, 10, C_ACCENT, center=True, mono=True, bold=True)
        # Title, subtitle, accent bar.
        self._blit(surface, px + pw // 2, "PAUSED", py + 52, 40, C_TEXT,
                   center=True, mono=True, bold=True)
        self._blit(surface, px + pw // 2,
                   "%s  //  %s" % (self.mode_name, AR.map_title(self.map_name)),
                   py + 104, 12, C_DIM, center=True, mono=True)
        pygame.draw.rect(surface, C_ACCENT,
                         (px + pw // 2 - 100, py + 126, 200, 3))
        self._pause_rects = {}
        # Status block: label left, value right.
        lx, rx = px + 28, px + pw - 28

        def row(y, label, value):
            self._blit(surface, lx, label, y, 11, C_DIM, mono=True, bold=True)
            val = self._font(14, True, True).render(str(value), True, C_TEXT)
            surface.blit(val, (rx - val.get_width(), y - 2))

        row(py + 150, "PLAYERS", "%d / %d" % (len(self.peers) + 1, self.players))
        row(py + 172, "MAP", AR.map_title(self.map_name))
        iy = py + 204
        # Same gate as the waiting card: no code is shown until the address
        # has settled, so the pause menu can never hand out a stale one.
        if self.sim is not None and self.room_code_ready():
            self._blit(surface, lx, "ROOM CODE", iy, 11, C_DIM,
                       mono=True, bold=True)
            _code_txt = self.share_code()
            _code_sz = 20 if len(_code_txt) <= 24 else (14 if len(_code_txt) <= 38 else 11)
            _code_max_w = max(80, (rx - 142) - lx)
            _code_shown = self._clip(_code_txt, self._font(_code_sz, True, True), _code_max_w)
            self._blit(surface, lx, _code_shown, iy + 18, _code_sz, C_ACCENT,
                       mono=True, bold=True)
            r_copy = pygame.Rect(rx - 132, iy + 12, 132, 40)
            self._action(surface, r_copy, "COPY CODE", True)
            self._pause_rects["copy"] = r_copy
            if self.share_host:
                self._blit(surface, lx,
                           "ADDRESS  %s:%d" % (self.share_host,
                                               self.share_port),
                           iy + 62, 12, C_TEXT, mono=True)
            note, col = self._forward_status()
            self._blit(surface, lx, note[:66], iy + 86, 11, col, mono=True)
        elif self.sim is not None:
            self._blit(surface, lx, "ROOM CODE", iy, 11, C_DIM,
                       mono=True, bold=True)
            self._blit(surface, lx, ROOM_CODE_PENDING_TEXT, iy + 16, 16,
                       C_DIM, mono=True)
            note, col = self._forward_status()
            self._blit(surface, lx, note[:66], iy + 44, 11, col, mono=True)
        else:
            self._blit(surface, px + pw // 2, "MATCH IN PROGRESS",
                       iy + 24, 16, C_CYAN, center=True, mono=True, bold=True)
        # ── standings ───────────────────────────────────────────────────
        # Name, side, kills, deaths. Ranked by the host's own ordering, which
        # is kills-then-deaths, so the table and the HUD chip can never
        # disagree about who is first.
        sy = py + _STAND_TOP
        self._blit(surface, lx, "STANDINGS", sy, 11, C_DIM, mono=True,
                   bold=True)
        pygame.draw.line(surface, C_PANEL_EDGE, (lx + 74, sy + 6),
                         (rx, sy + 6), 1)
        self._blit(surface, rx - 30, "K", sy, 11, C_DIM, mono=True, bold=True)
        self._blit(surface, rx, "D", sy, 11, C_DIM, mono=True, bold=True)
        for i, line in enumerate(_rows):
            ry = sy + _STAND_HEAD + i * _STAND_ROW
            mine = line[3]
            col = C_CYAN if mine else C_TEXT
            tag = AR.TEAM_NAMES.get(line[4], "") if line[4] is not None else ""
            self._blit(surface, lx, line[1][:20], ry, 13, col, mono=True,
                       bold=mine)
            self._blit(surface, lx + 168, tag, ry, 12, C_DIM, mono=True)
            self._blit(surface, rx - 30, line[2], ry, 13, col, mono=True,
                       bold=True)
            self._blit(surface, rx, line[0], ry, 13, col, mono=True, bold=True)
        # ── buttons ─────────────────────────────────────────────────────
        by_btn = sy + _STAND_HEAD + len(_rows) * _STAND_ROW + _BTN_GAP
        r_resume = pygame.Rect(px + 70, by_btn, pw - 140, _BTN_H)
        r_leave = pygame.Rect(px + 70, by_btn + _BTN_H + 8, pw - 140, _BTN_H)
        self._action(surface, r_resume, "RESUME", True)
        self._action(surface, r_leave, "LEAVE MATCH", False)
        self._pause_rects["resume"] = r_resume
        self._pause_rects["leave"] = r_leave
        # Host-only, and only with somebody to remove. Sitting permanently on
        # screen would be noise for a host playing alone, and a button that is
        # always there invites being hit by accident -- which is what a kick
        # in somebody else's match would do.
        if self.sim is not None and self.peers:
            r_kick = pygame.Rect(px + 70, by_btn + (_BTN_H + 8) * 2, pw - 140, 32)
            self._action(surface, r_kick,
                         "REMOVE ALL PLAYERS (%d)" % len(self.peers), False)
            self._pause_rects["kick"] = r_kick
        self._blit(surface, px + pw // 2, "ESC - RESUME", py + ph - 20, 12,
                   C_DIM, center=True, mono=True)

    def _draw_scoreboard(self, surface):
        """Hold-Tab smoked-glass standings overlay with live Ping & Alive status."""
        from ui import mp_hud as _mphud
        rows = self.standings()
        st = self._match_state or {}
        mode = st.get("mode") or self.mode_name or AR.MODE_FFA
        ping_ms = None
        if self.sim is None and getattr(self, "net_telemetry", None) is not None:
            ping_ms = self.net_telemetry.stats().get("rtt_ms")
        _pill, _qual, full_conn = self._connection_summary()
        # Damage column: published telemetry (Milestone 1) keyed by slot.
        dmg_map = {}
        for _pid, _t in (st.get("telemetry") or {}).items():
            try:
                dmg_map[str(_pid)] = int((_t or {}).get("dmg", 0))
            except (TypeError, ValueError, AttributeError):
                pass
        _mphud.draw_scoreboard_overlay(
            surface,
            mode=mode,
            map_title=AR.map_title(self.map_name),
            clock=st.get("clock"),
            score_limit=st.get("score_limit") or AR.score_limit_for(mode),
            overtime=bool(st.get("overtime") or st.get("phase") == "overtime"),
            team_scores=st.get("team_scores") or {},
            rows=rows,
            assists=st.get("assists") or {},
            damage=dmg_map,
            dead_ids=self._down_ids(),
            local_id=self._local_slot(),
            defusal=st.get("defusal") if mode == AR.MODE_DEFUSAL else None,
            ping_ms=ping_ms,
            is_host=(self.sim is not None),
            conn_summary=full_conn,
            last_payout=getattr(self, "_last_payout", None),
        )

    def standings(self):
        """The full ranked table as [(deaths, name, kills, is_me, team)].

        Ranked by the host's ordering, not re-sorted here. The host already
        publishes kills-then-deaths and both the HUD chip and this table read
        that same list, so re-sorting in the UI is the one way to end up with
        a chip that says "3/5" next to a table that has you second.
        """
        rows = []
        if self.sim is not None:
            board = self.sim.scoreboard()
        else:
            board = (self._match_state or {}).get("scoreboard") or ()
        local_id = self.sess.local_id if self.sess is not None else 0
        teams = (self._match_state or {}).get("teams", {}) or {}
        for pid, kills, deaths in list(board)[:MAX_PLAYERS]:
            try:
                pid = int(pid)
            except (TypeError, ValueError):
                continue
            rows.append((int(deaths), self.name_of(pid), int(kills),
                         pid == local_id, teams.get(str(pid)), pid))
        return rows


    def _get_lan_scanner(self):
        if self._lan_scanner is None:
            was_open = _disc.has_shared_lan_scanner()
            self._lan_scanner = _disc.shared_lan_scanner()
            if not was_open:
                self._owns_lan_scanner = True
        return self._lan_scanner

    def lan_rooms(self):
        """Live LAN-discovered arena rooms for the JOIN MATCH tab."""
        scanner = self._get_lan_scanner()
        block_self = not _allow_self_join()
        return scanner.rooms(
            ignore_local=block_self,
            ignore_machine=self._machine_tag if block_self else "",
        )

    def draw_panel(self, surface):
        """Live 3D operations panel (HOST MATCH / JOIN MATCH tabs)."""
        if self.panel_tab == "join":
            scanner = self._get_lan_scanner()
            if self._prev_panel_tab != "join":
                scanner.flush_and_probe(clear_rooms=False)
            scanner.poll()
        self._prev_panel_tab = self.panel_tab
        _mp_style.draw_entry(self, surface, pygame.Rect(PANEL_X, PANEL_Y, PANEL_W, PANEL_H))

    def _draw_name_box(self, surface, box):
        """The callsign field: focus ring, caret, and a sample when empty.

        Same treatment as the address field, and for the same reason: an empty
        box with no hint teaches nothing about what belongs in it.
        """
        focused = self.selected_field == "name"
        _mp_style.glass_panel(surface, box, alpha=216,
                              rgb=(14, 18, 24) if focused else (10, 12, 16),
                              left_bar=C_CYAN if focused else (70, 62, 50))
        if focused:
            pygame.draw.rect(surface, C_CYAN, box, 1)
        font = _mp_style.mono_font(12, "semibold" if self.player_name else "regular")
        if self.player_name:
            shown, col = self.player_name, C_TEXT
        else:
            # Bucketed on the clock, never per frame, so the hint does not
            # flicker into a different name every few milliseconds.
            sample = NAME_SAMPLES[(_now_ms() // 3000)
                                  % len(NAME_SAMPLES)]
            shown = "CALLSIGN / %s-204" % sample
            col = C_DIM
        blink = (_now_ms() // 500) % 2 == 0
        caret = "_" if (focused and blink) else ""
        shown_t = self._clip(shown + caret, font, max(24, box.w - 20))
        s = font.render(shown_t, True, col)
        surface.blit(s, (box.x + 10, box.centery - s.get_height() // 2))
        self._name_rect = box

    def _draw_addr_box(self, surface, box):
        """The room-code / address field: focus ring, caret, and a real example.

        A blank box tells a first-time player nothing about the format they
        are meant to type, so an empty field shows a sample room code instead
        of being empty.
        """
        focused = self.selected_field == "address"
        _mp_style.glass_panel(surface, box, alpha=220,
                              rgb=(14, 20, 26) if focused else (10, 13, 18),
                              left_bar=C_CYAN if focused else (74, 90, 102))
        if focused:
            pygame.draw.rect(surface, C_CYAN, box, 1)
        font = _mp_style.mono_font(13, "semibold" if self.address else "regular")
        if self.address:
            shown, col = self.address, C_TEXT
        else:
            # The sample prefix rotates slowly through the in-universe pool so
            # the hint teaches that codes are not all "ACAR-...". Bucketed on
            # the clock, never per frame, or the field would flicker.
            pool = roomcode.PREFIX_POOL
            sample = pool[(_now_ms() // 3000) % len(pool)]
            shown = "ROOMCODE@TOKEN or host:port"
            col = C_DIM
        # Only the caret blinks; blinking the whole line read as a glitch.
        blink = (_now_ms() // 500) % 2 == 0
        caret = "_" if (focused and blink) else ""
        shown_t = self._clip(shown + caret, font, max(24, box.w - 20))
        s = font.render(shown_t, True, col)
        surface.blit(s, (box.x + 12, box.centery - s.get_height() // 2))
        self._addr_rect = box

    def _draw_playit_box(self, surface, box):
        """The host's playit.gg tunnel address field."""
        focused = self.selected_field == "playit"
        _mp_style.glass_panel(surface, box, alpha=216,
                              rgb=(14, 18, 24) if focused else (10, 12, 16),
                              left_bar=C_CYAN if focused else (70, 62, 50))
        if focused:
            pygame.draw.rect(surface, C_CYAN, box, 1)
        font = _mp_style.mono_font(11)
        if self.playit_address:
            shown, col = self.playit_address, C_TEXT
        else:
            shown, col = "EMPTY - HOST MATCH SETS UP PLAYIT", C_DIM
        blink = (_now_ms() // 500) % 2 == 0
        caret = "_" if (focused and blink) else ""
        shown_t = self._clip(shown + caret, font, max(24, box.w - 18))
        s = font.render(shown_t, True, col)
        surface.blit(s, (box.x + 10, box.centery - s.get_height() // 2))
        self._playit_rect = box

    def _draw_host_steps(self, surface, x, y):
        """The three hosting steps: accent number, bold action, dim note.

        Each part gets its own weight and the note column is aligned on the
        widest action, so the block scans as three parallel instructions
        instead of one run of monospace.
        """
        act_x = x + 26
        note_x = act_x + max(self._font(12, True, True).size(a)[0]
                             for _, a, _ in HOST_STEPS) + 18
        for i, (num, action, note) in enumerate(HOST_STEPS):
            ly = y + i * 18
            self._blit(surface, x + 2, num, ly, 12, C_ACCENT, mono=True,
                       bold=True)
            self._blit(surface, act_x, action, ly, 12, C_TEXT, mono=True,
                       bold=True)
            self._blit(surface, note_x, note, ly, 12, C_DIM, mono=True)

    def _draw_footer_note(self, surface, panel, back_r, iw):
        """Right half of the footer: the status line, or an ESC hint.

        The status used to be drawn under the BACK button, which is what made
        the panel grow past its own bottom edge on a long error; a fixed
        footer row gives it a home that cannot overflow.
        """
        font = self._font(12, False, True)
        if self.status:
            bad = ("could not" in self.status or "closed" in self.status
                   or "cannot" in self.status)
            col = C_BAD if bad else C_ACCENT
            text = self._clip(self.status, font, iw - 174)
        else:
            col, text = C_DIM, "ESC  BACK"
        surf = font.render(text, True, col)
        cy = back_r.centery
        surface.blit(surf, (panel.x + panel.w - PAD - surf.get_width(),
                            cy - surf.get_height() // 2))

    def _section(self, surface, label, x, y, w):
        """Small-caps section header with a trailing rule, like the tabs.

        Returns the y for the section's first control, one GAP_LABEL below.
        """
        self._blit(surface, x, label, y, 11, C_DIM, mono=True, bold=True)
        tw = self._font(11, True, True).size(label)[0]
        pygame.draw.line(surface, C_PANEL_EDGE,
                         (x + tw + 10, y + 6), (x + w, y + 6), 1)
        return y + 8 + GAP_LABEL

    def _row(self, surface, r, label, selected):
        """A selectable row: orange when chosen, lit on hover."""
        hovered = r.collidepoint(get_scaled_mouse())
        if selected:
            bg, fg, border = (36, 27, 12), C_ACCENT, C_ACCENT
        elif hovered:
            bg, fg, border = C_ROW_HOVER, C_TEXT, C_PANEL_EDGE
        else:
            bg, fg, border = C_ROW_BG, C_DIM, (40, 32, 22)
        pygame.draw.rect(surface, bg, r)
        pygame.draw.rect(surface, border, r, 1)
        if selected:
            # Solid orange spine on the left: the browser's selection cue.
            pygame.draw.rect(surface, C_ACCENT, (r.x, r.y, 3, r.h))
        self._blit(surface, r.centerx, label, r.centery, 14, fg,
                   center=True, mono=True, bold=selected, middle=True)

    def _action(self, surface, r, label, primary):
        """HOST is the primary action, so it gets the orange treatment."""
        hovered = r.collidepoint(get_scaled_mouse())
        if primary:
            bg = (250, 189, 107) if hovered else C_ACCENT
            fg = (12, 12, 14)
        else:
            bg = C_ROW_HOVER if hovered else C_ROW_BG
            fg = C_TEXT if hovered else C_CYAN
        pygame.draw.rect(surface, bg, r)
        pygame.draw.rect(surface, C_ACCENT if primary else C_PANEL_EDGE,
                         r, 1)
        label = self._clip(label, self._font(16, True, True), r.w - 20)
        self._blit(surface, r.centerx, label, r.centery, 16, fg, center=True,
                   mono=True, bold=True, middle=True)

    def _back(self, surface, r):
        """A real bordered button, not a bare word: the old text-only BACK
        gave a 150px-wide hit target that looked like plain footer text."""
        hovered = r.collidepoint(get_scaled_mouse())
        pygame.draw.rect(surface, C_ROW_HOVER if hovered else C_ROW_BG, r)
        pygame.draw.rect(surface, C_ACCENT if hovered else C_PANEL_EDGE, r, 1)
        self._blit(surface, r.centerx, "BACK", r.centery, 13,
                   C_TEXT if hovered else C_DIM, center=True, mono=True,
                   bold=hovered, middle=True)

    def _clip(self, text, font, max_w):
        """Truncate *text* to *max_w* with an ellipsis.

        Text drawn past its control's edge does not wrap in pygame -- it just
        spills over the border, so every value that can grow (a typed
        address, a status line) is fitted before it is drawn.
        """
        text = str(text)
        if font.size(text)[0] <= max_w:
            return text
        while text and font.size(text + "...")[0] > max_w:
            text = text[:-1]
        return text + "..."


    def _btn(self, surface, label, x, y, tag):
        r = pygame.Rect(x, y, 210, 30)
        hovered = r.collidepoint(get_scaled_mouse())
        pygame.draw.rect(surface, (70, 56, 38) if hovered else (26, 23, 19), r)
        pygame.draw.rect(surface, (90, 130, 170), r, 1)
        self._blit(surface, x + r.w // 2, label, y + 8, 18, (210, 225, 240),
                   center=True)
        self._btn_rects[tag] = r

    def _blit(self, surface, x, text, y, size, color, center=False,
              mono=False, bold=False, middle=False):
        """Draw one line of text at (x, y) -- or centred on x.

        ``mono`` switches to Consolas to match the rest of the game's UI.
        ``center`` centres horizontally on x; ``middle`` centres vertically
        on y (optical centring inside a control, instead of the old "y + half
        the font size - 7" guess, which drifted as the chip heights changed).
        Fonts are cached per (size, bold): building a pygame Font every call
        is the single most expensive thing a hand-rolled panel can do.
        """
        surf = self._font(size, bold, mono).render(str(text), True, color)
        sx = (x - surf.get_width() // 2) if center else x
        sy = (y - surf.get_height() // 2) if middle else y
        surface.blit(surf, (int(sx), int(sy)))

    @staticmethod
    def _font(size, bold=False, mono=False):
        key = (int(size), bool(bold), bool(mono))
        cache = MatchScreen._fonts
        f = cache.get(key)
        if f is None:
            try:
                if mono:
                    f = pygame.font.SysFont("Consolas", int(size), bold=bold)
                else:
                    f = pygame.font.Font(None, int(size))
            except Exception:
                f = pygame.font.Font(pygame.font.get_default_font(),
                                     int(size))
            cache[key] = f
        return f

    def _flush_and_close(self, peer):
        """Deliver everything queued, then half-close before closing.

        Closing a socket that still holds UNREAD data makes Windows abort the
        connection (RST) instead of finishing it, and an abort DISCARDS the
        announcement still sitting in the peer's receive buffer -- so the peer
        only ever learns that something went wrong, never what. Draining the
        peer's input and shutting down only the WRITE side is what makes the
        last packet actually land.

        Shared by the host-left announcement and the kick, because they have
        exactly the same requirement and getting it right in one place and not
        the other means a kicked player is told their wifi failed.
        """
        if peer.wire is not None:
            try:
                peer.wire.flush()
            except Exception:
                pass
        if peer.sock is not None:
            for _ in range(64):
                try:
                    if not peer.sock.recv(65536):
                        break
                except (BlockingIOError, OSError):
                    break
            try:
                peer.sock.shutdown(socket.SHUT_WR)
            except OSError:
                pass
        peer.close()

    def _end_hosted_session(self, reason):
        """Tell every client this session is over, while we can still talk.

        The host IS the match: there is no host migration, so the host
        leaving ends the session for everybody, not just for itself. This is
        the packet that makes that official -- a client that merely sees the
        socket die cannot tell "host quit" from "my connection dropped", and
        the honest answer changes what you do next (rejoin vs. wait).

        Safe to call on any path: a client has no peers and no sim, so it
        does nothing, which is why teardown can call it unconditionally.
        """
        sess = self.sess
        if sess is None or self.sim is None:
            return
        if not self.peers and not self._pending_peers:
            return
        try:
            sess.send_host_left(reason)
        except Exception:
            # A dead socket is the caller's problem, not ours; this is a
            # courtesy message and must never block the teardown behind it.
            pass
        for p in list(self.peers):
            self._flush_and_close(p)

    def _end_session_remotely(self, reason, reconnect=False):
        """Handle a host message or transport failure without conflating them.

        Explicit host-left/kick packets are terminal. A silent socket failure
        gets a short automatic rejoin attempt using the original invite.
        """
        if reconnect and self._begin_reconnect(reason):
            return
        self.leave_match()
        self.status = reason or "match ended"
        self._say((reason or "MATCH ENDED").upper(), 3.0)

    def _local_carry(self):
        """Weapon ids the local player is carrying, newest information first.

        The host is authoritative, so it reads the sim directly; a client
        reads the loadout the host published in the match-state packet. Both
        feed the same two things: the HUD strip that shows which number keys
        do anything, and the note that explains a refused switch.
        """
        local_id = self.sess.local_id if self.sess is not None else 0
        sim_players = getattr(self.sim, "players", None)
        if isinstance(sim_players, dict) and local_id in sim_players:
            return list(AR.owned_weapons(sim_players[local_id]))
        carry = (self._match_state or {}).get("carry") or {}
        # Every player spawns with a pistol. The first match-state packet is
        # published at 2 Hz, so a newly joined client must not spend its
        # first half-second with no known loadout and a silent Q key.
        return list(carry.get(str(local_id)) or (AR.DEFAULT_WEAPON,))

    def _request_weapon(self, weapon_id):
        """Ask the host to equip *weapon_id*, or say why we cannot.

        The request always goes out -- the host has the final say, because
        letting a client equip whatever it names would make every weapon
        pickup on the map pointless. But the host refusing is invisible to
        the player who pressed the key, so when we already know the gun is
        not in our loadout we say so immediately instead of letting the key
        feel broken.
        """
        self._want_weapon = weapon_id
        carry = self._local_carry()
        if carry and weapon_id not in carry:
            self._say("%s NOT PICKED UP" % AR.weapon_stats(weapon_id)["name"])

    def _request_cycle(self):
        """Cycle once, and explain why nothing changes with one gun.

        A new player starts with only the pistol; rifle/SMG crates add
        weapons. Without a note, pressing Q before the first pickup looks
        exactly like a broken control. Still send the request if a client's
        last loadout packet is stale and the host just granted a pickup.
        """
        if self.waiting_for_player():
            return
        self._want_cycle = True
        carry = self._local_carry()
        if len(carry) == 1:
            self._say("PICK UP A WEAPON CRATE TO SWITCH")

    def _say(self, text, secs=TOAST_SECONDS):
        """Show a short-lived note on the match screen."""
        self._toast = text
        self._toast_left = secs

    def leave_match(self):
        """Back to the entry panel, keeping the map choice.

        (This used to call _teardown() twice and then force mode "closed",
        so a dropped host threw the player all the way back to the server
        browser instead of the panel the docstring promises.)
        """
        self._reconnect_active = False
        self._reconnect_connecting = False
        self._reconnect_target = None
        self._reconnect_deadline = 0.0
        self._teardown()
        self.mode = "panel"
        self.status = "left the match"

    def _teardown(self, announce_leave=True):
        # Intentional exits tell the host to release the temporary seat; a
        # transport failure opts out so the host can keep the player state.
        if announce_leave and self.mode == "playing" \
                and self.sess is not None and not self.sess.is_host:
            try:
                self._send_reliable(P.make_match_leave())
                if self.sock is not None:
                    sock, self.sock = self.sock, None
                    sock.shutdown(socket.SHUT_WR)
                    threading.Thread(target=_linger_close, args=(sock,),
                                     name="mleave", daemon=True).start()
            except Exception:
                pass
        # Say goodbye BEFORE the sockets close. Every path that ends a
        # hosted session funnels through here, so announcing from here is
        # what guarantees a client is never simply abandoned: without it, a
        # host pressing LEAVE looked exactly like the client's own wifi
        # dropping, and the client sat in a dead arena waiting for a
        # snapshot that could not come.
        self._end_hosted_session("host ended the session")
        with self._tunnel_lock:
            self._host_token = None
            proc, self._tunnel_proc = self._tunnel_proc, None
        if proc is not None:
            tcp_tunnel.stop_process(proc)
        self._tunnel_active = False
        self._tunnel_pending = False
        self._stop_lan_broadcast()
        if self._lan_scanner is not None:
            self._lan_scanner.flush_and_probe(clear_rooms=True)
            self._lan_scanner = None
        self._prev_panel_tab = None
        self._allow_lan_broadcast = True
        for p in self.peers:
            p.close()
        self.peers = []
        for p in self._pending_peers:
            p.close()
        self._pending_peers = []
        self._reconnect_reservations = {}
        self._match_started = False
        self._session_phase = "lobby"
        self._countdown_left = 0.0
        self._room_state_last = 0.0
        self._intro_left = 0.0
        self._intro_armed = False
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None
        if self.srv is not None:
            try:
                self.srv.close()
            except OSError:
                pass
            self.srv = None
        if getattr(self, "_host_udp_worker", None) is not None:
            self._host_udp_worker.stop()
            self._host_udp_worker = None
        if getattr(self, "_client_udp_worker", None) is not None:
            self._client_udp_worker.stop()
            self._client_udp_worker = None
        if getattr(self, "_udp_relay", None) is not None:
            try:
                self._udp_relay.unregister()
            except Exception:
                pass
            self._udp_relay = None
        self._relay_code_active = False
        self._compact_share = False
        self._relay_routes = {}
        self._client_relay_addr = None
        self._client_relay_rid = 0
        self._client_relay_shim = None
        if getattr(self, "udp_srv", None) is not None:
            try:
                self.udp_srv.close()
            except OSError:
                pass
            self.udp_srv = None
        if getattr(self, "udp_sock", None) is not None:
            try:
                self.udp_sock.close()
            except OSError:
                pass
            self.udp_sock = None
        self._udp_peers_by_token = {}
        self._udp_token = ""
        self._udp_peer_addr = None
        self._udp_active = False
        self._udp_nonce = None
        self._udp_pending_nonces = deque(maxlen=8)
        self._udp_acked_nonce = None
        self._udp_next_probe = 0.0
        self._udp_last_rx = 0.0
        self._udp_last_snapshot = 0.0
        self._udp_started_at = 0.0
        self._udp_probe_sent_at = 0.0
        self._udp_fallback_until = 0.0
        self._udp_puncher = None
        self._client_puncher = None
        self._udp_candidates = []
        self._udp_punch_until = 0.0
        self._udp_last_pong_at = 0.0
        self._udp_sent_cands = ()
        self._client_rudp = None
        with self._client_rudp_lock:
            self._client_rudp_inbox.clear()
        self._udp_only_client = False
        self._udp_unproven_since = None
        with self._udp_lock:
            self._udp_join_queue.clear()
        self._udp_join_seen = {}
        self.sim = None
        self.view = None
        self.sess = None
        self._rmb_down = False
        self._focus_lost = False
        if self._grabbed:
            self._grabbed = False
            try:
                if pygame.display.get_init() and pygame.display.get_surface() is not None:
                    pygame.event.set_grab(False)
            except Exception:
                pass
        self._peer_addr = None
        self._client_tick = 0.0
        self._latest_snap_tick = None
        self._latest_snap_at = 0.0
        self.buf = b""
        self.paused = False
        self._pause_rects = {}
        self._wait_rects = {}
        self._lobby_rects = {}
        self._buy_open = False
        self._buy_rects = {}
        self._spectate_idx = 0
        # Hold-Tab standings overlay. Kept as a flag set on keydown and cleared
        # on keyup rather than read from the global key state, so a Tab that was
        # already down when the window gained focus cannot leave it stuck open.
        self._scoreboard = False
        self._local_firing_prev = False
        self._remote_firing_prev = {}
        self._want_weapon = None
        self._want_cycle = False
        self._want_drop = False
        self._want_pickup = False
        self._want_throw = 0
        self._want_melee = False
        self._util_sel = 0
        self._bot_dir = None
        self._bot_count = 0
        self._lobby_overlay = False
        self._df_act_client = None
        self._toast = ""
        self._toast_left = 0.0
        self._last_recv = None
        # Chat, respawn clocks and killer attribution are all per-session
        # state. Left in place across sessions they would surface the last
        # match's messages on the next one's opening frame.
        self._composing = False
        self._chat_input = ""
        self._chat_messages = []
        self._respawn = {}
        self._host_dead = set()
        self._last_killer = None
        self._round_end_played = False
        self._peer_chat_last = {}
        self._killfeed = []
        self.room_code = ""
        self.code_prefix = None
        self.share_host = ""
        self.share_port = 0
        self.forwarded = False
        self._port_verified = None
        self.forward_note = ""
        self._udp_public_ok = None
        self._tunnel_pending = False
        self._tunnel_active = False
        self._hamachi_active = False
        self._lan_only = False
        self._playit_active = False
        self._network_check_pending = False

    def _is_defusal(self):
        if self.sim is not None:
            return self.sim.rules.mode == AR.MODE_DEFUSAL
        return (self._match_state or {}).get("mode", self.mode_name) == AR.MODE_DEFUSAL

    def _request_buy(self, item_id):
        """Buy one item from the Defusal Buy Menu (host local or TCP to host)."""
        if self.mode == "hosting" and self.sim is not None:
            ok, note = self.sim.buy_item(0, item_id)
            self._say(note, 1.4)
            if ok:
                self.sess.world = self.sim.snapshot_entities()
                self.sess.broadcast()
                self._publish_room_state(force=True)
            return ok
        msg = P.make_buy(item_id)
        if msg is not None:
            return self._send_reliable(msg)
        return False

    def maps(self):
        return AR.maps_for_mode(self.mode_name)

    def open_join_direct(self, address):
        """Open the match screen on JOIN MATCH and connect to ``address`` immediately."""
        self.open_panel()
        self.panel_tab = "join"
        self.address = str(address or "").strip()[:ADDR_MAX_CHARS]
        self.selected_field = "address"
        self.request_join()

    def close(self):
        """Leave the match and drop every socket."""
        self._reconnect_active = False
        self._reconnect_connecting = False
        self._reconnect_target = None
        self._reconnect_deadline = 0.0
        self._teardown()
        if self._owns_lan_scanner:
            _disc.close_shared_lan_scanner()
            self._owns_lan_scanner = False
        self.mode = "closed"
        self.status = ""
