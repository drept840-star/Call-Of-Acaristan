"""Standalone UDP rendezvous + binary packet relay for Call of Acaristan.

Run it on any VPS or LAN box with a reachable UDP port:

    python tools/mp_udp_relay.py                       # 0.0.0.0:27020
    python tools/mp_udp_relay.py --port 27020 --ttl 35

Then point players at it with:

    ACA_MP_RELAY=<server-ip>:27020

What it does (one single UDP socket, stdlib only):
  1. Registers hosts under short 4-symbol Crockford base32 room codes
     (e.g. ``KRAP-8K3P``) instead of long packed IP+port+token strings or
     TCP tunnel hostnames.
  2. Observes both peers' true NAT-mapped reflexive UDP addresses and sends
     ``rpeer`` / ``rmatch`` so they punch straight to direct P2P UDP with zero
     TCP involvement.
  3. When hard NAT/CGNAT blocks direct hole-punching, forwards binary
     ``AR\\x01`` + 4-byte ``route_id`` datagrams between the two endpoints
     with zero JSON parsing on the 60 Hz hot path -- keeping the match 100% UDP.
"""

import argparse
import os
import secrets
import select
import signal
import socket
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

from net import udp_relay as UR  # noqa: E402

ALPHABET = UR._ALPHABET
DEFAULT_TTL = 35.0
DEFAULT_ROUTE_TTL = 60.0
MAX_ROOMS = 2048
MAX_ROUTES = 8192
MAX_CLIENTS_PER_ROOM = 16
REG_MIN_GAP = 0.5
REG_BURST = 4


class UdpRendezvousServer(object):
    """Single-socket UDP room registry, punch signaler, and binary relay."""

    def __init__(self, host="0.0.0.0", port=UR.DEFAULT_RELAY_PORT,
                 room_ttl=DEFAULT_TTL, route_ttl=DEFAULT_ROUTE_TTL,
                 max_rooms=MAX_ROOMS, max_routes=MAX_ROUTES):
        self.host = str(host)
        self.port = int(port)
        self.room_ttl = max(5.0, float(room_ttl))
        self.route_ttl = max(10.0, float(route_ttl))
        self.max_rooms = max(1, int(max_rooms))
        self.max_routes = max(1, int(max_routes))

        self.sock = None
        self.rooms = {}          # code_body -> dict
        self.routes = {}         # route_id -> dict(host, client, last_seen)
        self._ip_reg = {}        # ip -> (tokens, last_ts)
        self._next_prune = 0.0

    def start(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind((self.host, self.port))
        sock.setblocking(False)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 512 * 1024)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 512 * 1024)
        except OSError:
            pass
        if os.name == "nt":
            try:
                sock.ioctl(0x9800000C, False)  # SIO_UDP_CONNRESET
            except (AttributeError, OSError, ValueError):
                pass
        self.sock = sock
        self.port = sock.getsockname()[1]
        return self.port

    def close(self):
        sock, self.sock = self.sock, None
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass

    def _allow_reg(self, ip, now):
        tokens, last = self._ip_reg.get(ip, (float(REG_BURST), now))
        tokens = min(float(REG_BURST), tokens + max(0.0, now - last) / REG_MIN_GAP)
        if tokens < 1.0:
            self._ip_reg[ip] = (tokens, now)
            return False
        self._ip_reg[ip] = (tokens - 1.0, now)
        return True

    def _mint_code(self):
        for _ in range(64):
            body = "".join(secrets.choice(ALPHABET) for _ in range(UR.SHORT_CODE_LEN))
            if body not in self.rooms:
                return body
        return ""

    def _mint_route_id(self):
        for _ in range(64):
            rid = secrets.randbits(31) or 1
            if rid not in self.routes:
                return rid
        return 0

    def _prune(self, now):
        if now < self._next_prune:
            return
        self._next_prune = now + 5.0
        for code in list(self.rooms):
            if now - self.rooms[code]["last_seen"] > self.room_ttl:
                self.rooms.pop(code, None)
        for rid in list(self.routes):
            if now - self.routes[rid]["last_seen"] > self.route_ttl:
                self.routes.pop(rid, None)
        if len(self._ip_reg) > 4096:
            cutoff = now - 60.0
            for ip in list(self._ip_reg):
                if self._ip_reg[ip][1] < cutoff:
                    self._ip_reg.pop(ip, None)

    def _send_json(self, obj, addr):
        raw = UR.encode_control(obj)
        if raw is not None and self.sock is not None:
            try:
                self.sock.sendto(raw, addr)
            except OSError:
                pass

    def handle_datagram(self, data, addr, now=None):
        """Process one UDP datagram. Returns ``True`` if forwarded/handled."""
        if not data:
            return False
        now = time.monotonic() if now is None else float(now)
        self._prune(now)

        # Hot path: pure binary relay forwarding (zero JSON parsing).
        if UR.is_relay_packet(data):
            _magic, rid = UR.RELAY_HEADER.unpack_from(data, 0)
            route = self.routes.get(rid)
            if route is None:
                return False
            if addr == route["host"]:
                dst = route["client"]
            elif addr == route["client"]:
                dst = route["host"]
            else:
                return False
            route["last_seen"] = now
            try:
                self.sock.sendto(data, dst)
            except OSError:
                return False
            return True

        msg = UR.decode_control(data)
        if msg is None:
            return False
        t = msg.get("t")

        if t == UR.T_RREG:
            return self._handle_rreg(msg, addr, now)
        if t == UR.T_RUNR:
            return self._handle_runr(msg, addr)
        if t == UR.T_RJOIN:
            return self._handle_rjoin(msg, addr, now)
        return False

    def _handle_rreg(self, msg, addr, now):
        code = UR.normalize_short_code(str(msg.get("code", "")))
        sec = str(msg.get("s", "")).strip()
        prefix = str(msg.get("p", "KRAP")).strip().upper()[:4] or "KRAP"
        if not all(ch.isalnum() and ch.isascii() for ch in prefix):
            prefix = "KRAP"
        token = str(msg.get("k", "")).strip().upper()[:32]
        cands = UR.clean_candidate_list(msg.get("c"))

        # Existing room refresh
        if code and code in self.rooms:
            room = self.rooms[code]
            if sec and secrets.compare_digest(room["secret"], sec):
                room["host_addr"] = addr
                room["cands"] = cands or room["cands"]
                room["token"] = token or room["token"]
                room["prefix"] = prefix
                room["last_seen"] = now
                self._send_json({
                    "t": UR.T_RREG_OK,
                    "code": code,
                    "p": prefix,
                    "full": UR.format_short_code(prefix, code),
                    "pub": [addr[0], addr[1]],
                    "s": room["secret"],
                }, addr)
                return True
            self._send_json({"t": UR.T_RERR, "msg": "expired room code"}, addr)
            return False

        # New registration
        if not self._allow_reg(addr[0], now):
            self._send_json({"t": UR.T_RERR, "msg": "registering too fast"}, addr)
            return False
        if len(self.rooms) >= self.max_rooms:
            self._send_json({"t": UR.T_RERR, "msg": "relay full"}, addr)
            return False
        body = self._mint_code()
        if not body:
            self._send_json({"t": UR.T_RERR, "msg": "no free room codes"}, addr)
            return False
        secret = secrets.token_hex(8)
        self.rooms[body] = {
            "host_addr": addr,
            "cands": cands,
            "token": token,
            "prefix": prefix,
            "secret": secret,
            "last_seen": now,
            "clients": set(),
        }
        self._send_json({
            "t": UR.T_RREG_OK,
            "code": body,
            "p": prefix,
            "full": UR.format_short_code(prefix, body),
            "pub": [addr[0], addr[1]],
            "s": secret,
        }, addr)
        return True

    def _handle_runr(self, msg, addr):
        code = UR.normalize_short_code(str(msg.get("code", "")))
        sec = str(msg.get("s", "")).strip()
        room = self.rooms.get(code)
        if room is not None and sec and secrets.compare_digest(room["secret"], sec):
            self.rooms.pop(code, None)
            # Drop relay routes owned by this room.
            for rid in list(self.routes):
                if self.routes[rid].get("room") == code:
                    self.routes.pop(rid, None)
            return True
        return False

    def _handle_rjoin(self, msg, addr, now):
        code = UR.normalize_short_code(str(msg.get("code", "")))
        if not code:
            self._send_json({"t": UR.T_RERR, "msg": "invalid room code"}, addr)
            return False
        room = self.rooms.get(code)
        if room is None or now - room["last_seen"] > self.room_ttl:
            self.rooms.pop(code, None)
            self._send_json({"t": UR.T_RERR, "msg": "room code not found"}, addr)
            return False
        if len(self.routes) >= self.max_routes:
            self._send_json({"t": UR.T_RERR, "msg": "relay full"}, addr)
            return False

        # Reuse existing route for the same client re-sending rjoin (idempotent).
        rid = 0
        for existing_rid, entry in self.routes.items():
            if entry.get("room") == code and entry["client"] == addr:
                rid = existing_rid
                entry["host"] = room["host_addr"]
                entry["last_seen"] = now
                break
        if not rid:
            if len(room["clients"]) >= MAX_CLIENTS_PER_ROOM:
                # Prune stale client addresses from this room before rejecting.
                live_clients = {
                    e["client"] for e in self.routes.values()
                    if e.get("room") == code and now - e["last_seen"] <= self.route_ttl
                }
                room["clients"] = live_clients
                if len(room["clients"]) >= MAX_CLIENTS_PER_ROOM:
                    self._send_json({"t": UR.T_RERR, "msg": "room busy"}, addr)
                    return False
            rid = self._mint_route_id()
            if not rid:
                self._send_json({"t": UR.T_RERR, "msg": "relay busy"}, addr)
                return False
            self.routes[rid] = {
                "room": code,
                "host": room["host_addr"],
                "client": addr,
                "last_seen": now,
            }
            room["clients"].add(addr)

        client_cands = UR.clean_candidate_list(msg.get("c"))
        host_addr = room["host_addr"]
        # Notify host so it punches direct UDP toward joiner immediately.
        self._send_json({
            "t": UR.T_RPEER,
            "rid": rid,
            "pub": [addr[0], addr[1]],
            "c": client_cands,
        }, host_addr)
        # Notify joiner with host's reflexive addr, local cands, route ID & join token.
        self._send_json({
            "t": UR.T_RMATCH,
            "rid": rid,
            "pub": [host_addr[0], host_addr[1]],
            "c": room["cands"],
            "k": room["token"],
        }, addr)
        return True

    def pump_once(self, timeout=0.05):
        if self.sock is None:
            return 0
        try:
            readable, _, _ = select.select([self.sock], [], [], max(0.0, float(timeout)))
        except (OSError, ValueError):
            return 0
        if not readable:
            return 0
        count = 0
        for _ in range(128):
            try:
                data, addr = self.sock.recvfrom(4096)
            except (BlockingIOError, InterruptedError):
                break
            except ConnectionResetError:
                continue
            except OSError:
                break
            self.handle_datagram(data, addr)
            count += 1
        return count


def main(argv=None):
    parser = argparse.ArgumentParser(description="Call of Acaristan UDP rendezvous + relay")
    parser.add_argument("--host", default="0.0.0.0", help="Bind IP (default 0.0.0.0)")
    parser.add_argument("--port", type=int, default=UR.DEFAULT_RELAY_PORT,
                        help="Bind UDP port (default %d)" % UR.DEFAULT_RELAY_PORT)
    parser.add_argument("--ttl", type=float, default=DEFAULT_TTL,
                        help="Room TTL in seconds (default %.0f)" % DEFAULT_TTL)
    parser.add_argument("--max-rooms", type=int, default=MAX_ROOMS)
    args = parser.parse_args(argv)

    srv = UdpRendezvousServer(host=args.host, port=args.port,
                              room_ttl=args.ttl, max_rooms=args.max_rooms)
    port = srv.start()
    print("KRAPNET UDP relay listening on %s:%d (ttl=%.0fs)" % (args.host, port, args.ttl),
          flush=True)

    stop = [False]

    def _sig(_signum, _frame):
        stop[0] = True

    signal.signal(signal.SIGINT, _sig)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _sig)

    try:
        while not stop[0]:
            srv.pump_once(timeout=0.1)
    finally:
        srv.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
