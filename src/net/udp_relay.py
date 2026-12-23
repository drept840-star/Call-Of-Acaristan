"""Client-side protocol and helpers for the UDP rendezvous + relay server.

Dependency-free (stdlib only, no pygame, no game imports) so headless tools
and ``tools/mp_udp_relay.py`` share the exact same wire framing.

What this gives multiplayer:
  1. Short 4-symbol Crockford base32 room codes (e.g. ``KRAP-8K3P``) instead of
     25-character packed IPv4+port+token strings or long tunnel hostnames.
  2. Pure UDP all the time: both peers register/lookup from their *live* match
     UDP socket so the relay observes the true NAT-mapped reflexive address and
     signals direct P2P hole-punching. If a hard NAT/CGNAT blocks direct UDP,
     both sides transparently wrap datagrams in a 7-byte binary relay header
     (``AR\\x01`` + 32-bit route ID) over the same UDP socket -- zero TCP.

Frame separation on the live UDP socket:
  - STUN replies start with ``0x00`` or ``0x01`` + magic cookie.
  - Binary relay packets start with ``b"AR\\x01"`` (first byte ``0x41``).
  - JSON gameplay/control datagrams start with ``b"{"`` (first byte ``0x7B``).
All three prefixes are strictly disjoint.
"""

import ipaddress
import json
import os
import socket
import struct
import time

DEFAULT_RELAY_PORT = 27020
ENV_RELAY = "ACA_MP_RELAY"

# Binary forwarding header: 3-byte magic + big-endian uint32 route_id.
RELAY_MAGIC = b"AR\x01"
RELAY_HEADER = struct.Struct("!3sI")
RELAY_HEADER_SIZE = RELAY_HEADER.size  # 7 bytes

# Short room code body: 4 Crockford base32 symbols (~1M simultaneous rooms).
SHORT_CODE_LEN = 4
_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_DECODE_MAP = {ch: ch for ch in _ALPHABET}
_DECODE_MAP.update({"I": "1", "L": "1", "O": "0", "U": "0"})

# Known display prefixes (kept in sync with net/roomcode.py; duplicated here
# only as fallback if imported standalone, otherwise loaded from roomcode).
try:
    from net import roomcode as _roomcode
    _PREFIXES = tuple(sorted(_roomcode.PREFIXES, key=len, reverse=True))
except Exception:
    _PREFIXES = ("ACAR", "KRAP", "KRPN", "MARU", "BIRI", "VOLK", "IPA", "MAG", "R12")

# Control message types (JSON over UDP between peer and rendezvous relay).
T_RREG = "rreg"         # host -> relay: register / refresh short room code
T_RREG_OK = "rreg_ok"   # relay -> host: assigned short code + secret + reflexive addr
T_RUNR = "runr"         # host -> relay: unregister room code
T_RJOIN = "rjoin"       # client -> relay: look up short code & allocate relay route
T_RMATCH = "rmatch"     # relay -> client: host pub/cands + route_id + join token
T_RPEER = "rpeer"       # relay -> host: incoming joiner pub/cands + route_id
T_RERR = "rerr"         # relay -> peer: human-readable error

KEEPALIVE_INTERVAL = 10.0
RETRY_INTERVAL = 0.6


def parse_relay_addr(text, default_port=DEFAULT_RELAY_PORT):
    """Parse ``host`` or ``host:port`` -> ``(host, port)`` or ``None``."""
    raw = str(text or "").strip()
    if not raw or any(ch.isspace() for ch in raw):
        return None
    if ":" in raw:
        host, _, port_s = raw.rpartition(":")
        host = host.strip().strip("[]")
        if not host:
            return None
        try:
            port = int(port_s)
        except ValueError:
            return None
    else:
        host = raw
        port = int(default_port)
    if not (1 <= port <= 65535):
        return None
    return host, port


def configured_relay_addr(setting_value=""):
    """Resolve the active rendezvous relay from env var or settings store."""
    env_val = os.environ.get(ENV_RELAY, "").strip()
    if env_val:
        if env_val.lower() in ("0", "off", "none", "false"):
            return None
        return parse_relay_addr(env_val)
    return parse_relay_addr(setting_value)


def normalize_short_code(text):
    """Return the canonical 4-char Crockford body, or ``""`` if not a short code.

    Accepts optional known prefix (``KRAP-8K3P`` or ``8K3P``), ignores case,
    spaces, and dashes, and rejects addresses (``.`` / ``:``), ``@TOKEN``
    strings, and full 11-char serverless room codes.
    """
    if not isinstance(text, str):
        return ""
    s = text.strip().upper().replace(" ", "")
    if not s or "." in s or ":" in s or "@" in s:
        return ""
    for prefix in _PREFIXES:
        if s.startswith(prefix + "-"):
            s = s[len(prefix) + 1:]
            break
    s = s.replace("-", "")
    if len(s) != SHORT_CODE_LEN:
        return ""
    out = []
    for ch in s:
        mapped = _DECODE_MAP.get(ch)
        if mapped is None:
            return ""
        out.append(mapped)
    return "".join(out)


def is_short_code(text):
    """True when *text* looks like a short relay room code (e.g. ``KRAP-8K3P``)."""
    return bool(normalize_short_code(text))


def format_short_code(prefix, body):
    """Format ``("KRAP", "8K3P")`` -> ``"KRAP-8K3P"``."""
    clean_body = normalize_short_code(body) or str(body or "").upper()
    clean_prefix = str(prefix or "KRAP").strip().upper()
    return "%s-%s" % (clean_prefix, clean_body) if clean_prefix else clean_body


def is_relay_packet(data):
    """True when *data* carries the 7-byte binary UDP relay header."""
    return (isinstance(data, (bytes, bytearray))
            and len(data) > RELAY_HEADER_SIZE
            and data[:3] == RELAY_MAGIC)


def wrap_relay(route_id, payload):
    """Prepend the binary relay header for *route_id* onto *payload* bytes."""
    rid = int(route_id) & 0xFFFFFFFF
    return RELAY_HEADER.pack(RELAY_MAGIC, rid) + bytes(payload)


def unwrap_relay(data):
    """Strip the binary relay header -> ``(route_id, payload_bytes)`` or ``None``."""
    if not is_relay_packet(data):
        return None
    _magic, rid = RELAY_HEADER.unpack_from(data, 0)
    return rid, bytes(data[RELAY_HEADER_SIZE:])


def relay_vaddr(route_id):
    """Virtual address tuple representing a peer reached via relay route ID."""
    return ("relay", int(route_id) & 0xFFFFFFFF)


def is_relay_vaddr(addr):
    """True when *addr* is a synthetic ``("relay", route_id)`` tuple."""
    return (isinstance(addr, tuple) and len(addr) == 2
            and addr[0] == "relay" and isinstance(addr[1], int))


def encode_control(obj):
    """Encode a relay JSON control dict -> bounded UTF-8 bytes or ``None``."""
    try:
        raw = json.dumps(obj, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    except (TypeError, ValueError):
        return None
    if len(raw) > 1200:
        return None
    return raw


def decode_control(data):
    """Decode a relay JSON control packet -> dict or ``None``."""
    if not isinstance(data, (bytes, bytearray)):
        return None
    if not data or data[0:1] != b"{" or len(data) > 1400:
        return None
    try:
        obj = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
        return None
    if not isinstance(obj, dict):
        return None
    t = obj.get("t")
    if t not in (T_RREG, T_RREG_OK, T_RUNR, T_RJOIN, T_RMATCH, T_RPEER, T_RERR):
        return None
    return obj


def is_relay_control_packet(data):
    """Quick check whether *data* is a relay JSON control message."""
    return decode_control(data) is not None


def clean_candidate_list(raw, limit=8):
    """Validate up to *limit* ``[ip, port]`` candidate pairs."""
    if not isinstance(raw, (list, tuple)):
        return []
    out = []
    seen = set()
    for item in raw:
        if not isinstance(item, (list, tuple)) or len(item) < 2:
            continue
        ip_s = str(item[0]).strip()
        try:
            ip = ipaddress.IPv4Address(ip_s)
        except (ipaddress.AddressValueError, ValueError):
            continue
        if ip.is_unspecified or ip.is_multicast or str(ip) == "255.255.255.255":
            continue
        if isinstance(item[1], bool):
            continue
        try:
            port = int(item[1])
        except (TypeError, ValueError):
            continue
        if not (1 <= port <= 65535):
            continue
        pair = (str(ip), port)
        if pair not in seen:
            seen.add(pair)
            out.append(pair)
            if len(out) >= limit:
                break
    return out


class RelaySendShim(object):
    """Socket-like wrapper that forwards ``sendto()`` through a relay route.

    Passing this as ``peer.udp_sock`` (or using it for client UDP sends) keeps
    ``Fanout``, ``ReliableUdpChannel``, and ``MatchSession`` completely unchanged
    while transparently relaying every datagram over pure UDP.
    """

    def __init__(self, sock, relay_addr, route_id):
        self._sock = sock
        self._relay_addr = relay_addr
        self._route_id = int(route_id) & 0xFFFFFFFF

    def sendto(self, data, _address=None):
        pkt = wrap_relay(self._route_id, data)
        return self._sock.sendto(pkt, self._relay_addr)

    @property
    def route_id(self):
        return self._route_id

    @property
    def relay_addr(self):
        return self._relay_addr


def resolve_relay_addr(addr):
    """Resolve ``(host, port)`` -> numeric ``(ipv4, port)`` or ``None``."""
    if not addr:
        return None
    host, port = addr
    try:
        infos = socket.getaddrinfo(str(host), int(port), socket.AF_INET,
                                   socket.SOCK_DGRAM)
    except OSError:
        return None
    if not infos:
        return None
    return infos[0][4][:2]


class UdpRelayClient(object):
    """Non-blocking host-side registration client running on the live UDP socket."""

    def __init__(self, relay_addr, sock, prefix="KRAP", token=""):
        self.raw_addr = relay_addr
        self.relay_addr = resolve_relay_addr(relay_addr)
        self._sock = sock
        self.prefix = str(prefix or "KRAP").upper()
        self.token = str(token or "")
        self.code_body = ""
        self.full_code = ""
        self.secret = ""
        self.public_addr = None
        self.last_error = ""
        self._registered = False
        self._next_send = 0.0
        self._pending_peers = []
        self._last_cands = []

    @property
    def registered(self):
        return self._registered and bool(self.full_code)

    def _send(self, obj):
        if self._sock is None or self.relay_addr is None:
            return False
        raw = encode_control(obj)
        if raw is None:
            return False
        try:
            self._sock.sendto(raw, self.relay_addr)
            return True
        except OSError:
            return False

    def pump(self, candidates=(), now=None):
        """Send initial registration or periodic keepalive without blocking."""
        if self.relay_addr is None:
            self.relay_addr = resolve_relay_addr(self.raw_addr)
            if self.relay_addr is None:
                return False
        now = time.monotonic() if now is None else float(now)
        if candidates:
            self._last_cands = [[ip, port] for ip, port in clean_candidate_list(candidates)]
        if now < self._next_send:
            return False
        msg = {
            "t": T_RREG,
            "p": self.prefix,
            "k": self.token,
            "c": self._last_cands,
        }
        if self.code_body and self.secret:
            msg["code"] = self.code_body
            msg["s"] = self.secret
        sent = self._send(msg)
        self._next_send = now + (KEEPALIVE_INTERVAL if self._registered else RETRY_INTERVAL)
        return sent

    def handle_control(self, msg, src_addr=None):
        """Process one decoded relay control dict. Returns ``True`` if consumed."""
        if not isinstance(msg, dict):
            return False
        if self.relay_addr is not None and src_addr is not None and src_addr != self.relay_addr:
            return False
        t = msg.get("t")
        if t == T_RREG_OK:
            body = normalize_short_code(str(msg.get("code", "")))
            sec = str(msg.get("s", "")).strip()
            if not body or not sec:
                return True
            self.code_body = body
            self.secret = sec
            self.prefix = str(msg.get("p") or self.prefix).upper()
            self.full_code = format_short_code(self.prefix, body)
            pub = clean_candidate_list([msg.get("pub")]) if msg.get("pub") else []
            if pub:
                self.public_addr = pub[0]
            self._registered = True
            self.last_error = ""
            self._next_send = time.monotonic() + KEEPALIVE_INTERVAL
            return True
        if t == T_RPEER:
            pub = clean_candidate_list([msg.get("pub")]) if msg.get("pub") else []
            cands = clean_candidate_list(msg.get("c"))
            rid = msg.get("rid")
            if isinstance(rid, int) and not isinstance(rid, bool) and rid > 0:
                targets = []
                for pair in pub + cands:
                    if pair not in targets:
                        targets.append(pair)
                self._pending_peers.append((rid & 0xFFFFFFFF, tuple(targets)))
            return True
        if t == T_RERR:
            self.last_error = str(msg.get("msg", "relay error"))[:120]
            if self.last_error.lower().startswith("expired"):
                self._registered = False
                self._next_send = 0.0
            return True
        return False

    def pop_peers(self):
        """Return and clear pending ``(route_id, candidate_addrs)`` tuples."""
        if not self._pending_peers:
            return []
        out = self._pending_peers
        self._pending_peers = []
        return out

    def unregister(self):
        """Best-effort room teardown on match exit."""
        if self.code_body and self.secret and self.relay_addr is not None:
            self._send({
                "t": T_RUNR,
                "code": self.code_body,
                "s": self.secret,
            })
        self._registered = False
        self.code_body = ""
        self.full_code = ""
        self.secret = ""
