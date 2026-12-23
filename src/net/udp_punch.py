"""Non-blocking STUN discovery and ICE-lite UDP hole-punching (stdlib only).

Why this lives on the gameplay UDP socket
-----------------------------------------
NAT routers map (internal_ip, internal_port) -> (public_ip, public_port).
Probing STUN from a throwaway socket learns the external port of the wrong
socket. Sending RFC 5389 Binding Requests from the live match UDP socket
itself learns the exact reflexive address peers must punch toward, while
STUN replies (first byte 0x01 + magic cookie 0x2112A442) are cleanly
disjoint from JSON gameplay datagrams (first byte 0x7B '{').

DNS lookups for public STUN servers run once in a daemon thread so the
60 Hz game loop never blocks. Loopback and LAN-only sessions skip external
STUN completely.
"""

import ipaddress
import os
import secrets
import socket
import struct
import threading
import time

from net import portmap
from net import protocol as P

STUN_MAGIC = 0x2112A442
STUN_MAGIC_BYTES = b"\x21\x12\xa4\x42"
STUN_BINDING_REQUEST = 0x0001
STUN_BINDING_RESPONSE = 0x0101

STUN_SERVERS = (
    ("stun.l.google.com", 19302),
    ("stun.cloudflare.com", 3478),
    ("stun1.l.google.com", 19302),
)

# Windows Winsock ioctl: suppress WSAECONNRESET (10054) on UDP recvfrom()
# after sending to an unreachable candidate port during hole-punching.
SIO_UDP_CONNRESET = 0x9800000C

_STUN_LOCK = threading.Lock()
_STUN_RESOLVED = None
_STUN_RESOLVING = False


def disable_udp_connreset(sock):
    """Prevent ICMP Port Unreachable from breaking nonblocking UDP on Windows."""
    if os.name != "nt" or sock is None:
        return
    try:
        sock.ioctl(SIO_UDP_CONNRESET, False)
    except (AttributeError, OSError, ValueError):
        pass


def clean_ipv4(addr):
    """Return a canonical unicast IPv4 string, or '' if unusable."""
    if not isinstance(addr, str):
        return ""
    try:
        ip = ipaddress.IPv4Address(addr.strip())
    except (ipaddress.AddressValueError, ValueError):
        return ""
    if ip.is_unspecified or ip.is_multicast or str(ip) == "255.255.255.255":
        return ""
    return str(ip)


def clean_candidate(pair):
    """Validate an (ip, port) tuple -> (ipv4_str, int_port) or None."""
    if not isinstance(pair, (list, tuple)) or len(pair) < 2:
        return None
    ip = clean_ipv4(pair[0])
    port = pair[1]
    if not ip or isinstance(port, bool):
        return None
    try:
        port = int(port)
    except (TypeError, ValueError):
        return None
    if not 1 <= port <= 65535:
        return None
    return (ip, port)


def is_stun_packet(data):
    """True when *data* carries the RFC 5389 STUN header + magic cookie."""
    return (isinstance(data, (bytes, bytearray))
            and len(data) >= 20
            and data[0] in (0x00, 0x01)
            and data[4:8] == STUN_MAGIC_BYTES)


def build_stun_request(txid=None):
    """Build one 20-byte RFC 5389 STUN Binding Request. -> (bytes, txid)."""
    if txid is None or len(txid) != 12:
        txid = secrets.token_bytes(12)
    else:
        txid = bytes(txid)
    pkt = struct.pack("!HHI", STUN_BINDING_REQUEST, 0, STUN_MAGIC) + txid
    return pkt, txid


def parse_stun_response(data, expected_txids=None):
    """Extract mapped (ipv4, port) from a STUN Binding Response, or None."""
    if not is_stun_packet(data):
        return None
    msg_type, _msg_len, magic = struct.unpack("!HHI", data[:8])
    if magic != STUN_MAGIC or msg_type != STUN_BINDING_RESPONSE:
        return None
    txid = bytes(data[8:20])
    if expected_txids is not None and txid not in expected_txids:
        return None

    mapped = None
    offset = 20
    while offset + 4 <= len(data):
        attr_type, attr_len = struct.unpack("!HH", data[offset:offset + 4])
        start = offset + 4
        end = start + attr_len
        if end > len(data):
            break
        value = data[start:end]
        offset = end + ((4 - (attr_len % 4)) % 4)
        if attr_type == 0x0020 and len(value) >= 8 and value[1] == 0x01:
            xport = struct.unpack("!H", value[2:4])[0] ^ (STUN_MAGIC >> 16)
            xaddr = struct.unpack("!I", value[4:8])[0] ^ STUN_MAGIC
            cand = clean_candidate((socket.inet_ntoa(struct.pack("!I", xaddr)), xport))
            if cand is not None:
                return cand
        elif attr_type == 0x0001 and len(value) >= 8 and value[1] == 0x01:
            mport = struct.unpack("!H", value[2:4])[0]
            maddr = struct.unpack("!I", value[4:8])[0]
            cand = clean_candidate((socket.inet_ntoa(struct.pack("!I", maddr)), mport))
            if cand is not None:
                mapped = cand
    return mapped


def _resolve_worker():
    global _STUN_RESOLVED, _STUN_RESOLVING
    resolved = []
    seen = set()
    for host, port in STUN_SERVERS:
        try:
            infos = socket.getaddrinfo(host, port, socket.AF_INET,
                                       socket.SOCK_DGRAM)
        except OSError:
            continue
        for info in infos:
            addr = clean_candidate(info[4][:2])
            if addr and addr not in seen:
                seen.add(addr)
                resolved.append(addr)
                break
    with _STUN_LOCK:
        _STUN_RESOLVED = tuple(resolved)
        _STUN_RESOLVING = False


def resolve_stun_servers_async():
    """Return cached resolved STUN (ip, port) tuples, starting DNS if needed."""
    global _STUN_RESOLVING
    with _STUN_LOCK:
        if _STUN_RESOLVED is not None:
            return _STUN_RESOLVED
        if not _STUN_RESOLVING:
            _STUN_RESOLVING = True
            threading.Thread(target=_resolve_worker, name="stun-dns",
                             daemon=True).start()
    return ()


def merge_candidates(existing, additions, limit=P.MAX_UDP_CANDIDATES):
    """Merge valid unique (ip, port) pairs into *existing* up to *limit*."""
    out = []
    seen = set()
    for seq in (existing or (), additions or ()):
        for pair in seq:
            cand = clean_candidate(pair)
            if cand is not None and cand not in seen:
                seen.add(cand)
                out.append(cand)
                if len(out) >= limit:
                    return out
    return out


class StunPuncher(object):
    """Gather local + STUN reflexive UDP candidates on a live match socket."""

    RETRY_INTERVAL = 0.18
    MAX_ROUNDS = 6
    STUN_WINDOW = 4.0

    def __init__(self, sock, enable_stun=True, extra_candidates=(),
                 stun_servers=None):
        self._sock = sock
        self._enable_stun = bool(enable_stun)
        self._stun_servers_override = (tuple(stun_servers)
                                       if stun_servers is not None else None)
        self._local = []
        self._extra = []
        self._public = []
        self._predicted = []
        self._replies = {}      # server_addr -> (pub_ip, pub_port)
        self._txids = {}        # txid_bytes -> server_addr
        self._rounds = 0
        self._started_at = time.monotonic()
        self._next_send = 0.0
        self._done = not self._enable_stun
        self._version = 0

        self._seed_local()
        for cand in extra_candidates or ():
            self.add_extra(cand)
        if self._enable_stun and self._stun_servers_override is None:
            resolve_stun_servers_async()

    def _seed_local(self):
        if self._sock is None:
            return
        try:
            local_port = int(self._sock.getsockname()[1])
        except (OSError, ValueError, TypeError, IndexError):
            return
        if not 1 <= local_port <= 65535:
            return
        seen = set()
        lan = clean_ipv4(portmap.local_ip())
        if lan and lan != "127.0.0.1":
            self._local.append((lan, local_port))
            seen.add(lan)
        # Include secondary Ethernet/Wi-Fi/VPN (Hamachi/Tailscale/Radmin/ZeroTier)
        # interfaces so multi-homed hosts/joiners connect directly without a relay.
        try:
            entries = socket.getaddrinfo(socket.gethostname(), None,
                                         socket.AF_INET, socket.SOCK_DGRAM)
        except OSError:
            entries = ()
        for entry in entries:
            ip = clean_ipv4(entry[4][0])
            if not ip or ip in seen or ip == "127.0.0.1" or ip.startswith("169.254."):
                continue
            seen.add(ip)
            self._local.append((ip, local_port))
            if len(self._local) >= 4:
                break
        self._local.append(("127.0.0.1", local_port))
        self._version += 1

    def add_extra(self, pair):
        cand = clean_candidate(pair)
        if cand is not None and cand not in self._extra:
            self._extra.append(cand)
            self._version += 1
            return True
        return False

    def refresh(self):
        """Re-open a brief STUN probe window (e.g. when a late peer joins)."""
        if not self._enable_stun:
            return
        # Clear prior STUN server replies so pump() actually re-probes and
        # refreshes NAT pinholes / detects any reassigned reflexive port.
        self._replies.clear()
        self._txids.clear()
        self._started_at = time.monotonic()
        self._rounds = 0
        self._next_send = 0.0
        self._done = False

    @property
    def version(self):
        return self._version

    def candidates(self):
        """Ordered unique candidates: public STUN, extra, predicted, LAN, loopback."""
        return tuple(merge_candidates(
            self._public,
            (self._extra + self._predicted + self._local),
            limit=P.MAX_UDP_CANDIDATES,
        ))

    def _servers(self):
        if self._stun_servers_override is not None:
            return self._stun_servers_override
        return resolve_stun_servers_async()

    def pump(self, now=None):
        """Send nonblocking STUN probes on the live socket until answered."""
        if self._done or self._sock is None:
            return False
        now = time.monotonic() if now is None else float(now)
        if now - self._started_at >= self.STUN_WINDOW or self._rounds >= self.MAX_ROUNDS:
            self._done = True
            return False
        if now < self._next_send:
            return False
        servers = self._servers()
        if not servers:
            return False
        targets = [s for s in servers[:2] if s not in self._replies]
        if not targets:
            self._done = True
            return False
        sent_any = False
        for srv in targets:
            pkt, txid = build_stun_request()
            try:
                self._sock.sendto(pkt, srv)
                self._txids[txid] = srv
                sent_any = True
            except OSError:
                pass
        if len(self._txids) > 16:
            for old in list(self._txids)[:-16]:
                self._txids.pop(old, None)
        self._rounds += 1
        self._next_send = now + self.RETRY_INTERVAL
        return sent_any

    def handle_packet(self, data, src_addr=None, now=None):
        """Process a STUN reply received on the match socket. -> bool changed."""
        if not is_stun_packet(data):
            return False
        mapped = parse_stun_response(data, expected_txids=self._txids)
        if mapped is None:
            return False
        txid = bytes(data[8:20])
        srv = self._txids.pop(txid, src_addr)
        before = self.candidates()
        if srv is not None:
            self._replies[srv] = mapped
        if mapped in self._public:
            self._public.remove(mapped)
        self._public.insert(0, mapped)
        if len(self._public) > 4:
            del self._public[4:]

        # Two distinct STUN servers answered: detect cone vs sequential
        # symmetric NAT and add bounded stride predictions if needed.
        if len(self._replies) >= 2:
            self._done = True
            vals = list(self._replies.values())
            ip1, p1 = vals[0]
            ip2, p2 = vals[1]
            if ip1 == ip2 and p1 != p2:
                delta = p2 - p1
                if 0 < abs(delta) <= 32:
                    step = 1 if delta > 0 else -1
                    for guess in (p2 + delta, p2 + 2 * delta,
                                  p2 + 3 * delta, p2 + step,
                                  p2 - step, p2 + 2 * step,
                                  p2 - 2 * step, p2 + 3 * step):
                        if 1 <= guess <= 65535:
                            cand = (ip2, guess)
                            if cand not in self._public and cand not in self._predicted:
                                self._predicted.append(cand)
        after = self.candidates()
        if after != before:
            self._version += 1
            return True
        return False
