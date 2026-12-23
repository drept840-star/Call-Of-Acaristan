"""LAN auto-discovery for the master server.

A separate module from the client because discovery is a fire-and-forget
UDP broadcast with a short timeout -- it is used at menu time, once, rather
than on a loop. Keeping it out of client.py means a headless tool can
import discovery without pulling in the client state machine.
"""

import json
import os
import secrets
import socket
import time

from net import protocol as P

LAN_ROOM_PORT = 27018
LAN_PROBE_PORT = 27019
LAN_ROOM_MAGIC = b"ACAR_ROOM_V1:"
LAN_ROOM_BYE_MAGIC = b"ACAR_ROOM_BYE_V1:"
LAN_ROOM_PROBE_MAGIC = b"ACAR_ROOM_PROBE_V1"

# Unique per running game process so a browser never displays its own process's
# lobby (or stale self-echoes) as a joinable remote LAN room.
_INSTANCE_ID = secrets.token_hex(8)
_CLOSED_ROOM_IDS = {}       # room_id -> monotonic expiry
_CLOSED_TOMBSTONE_S = 8.0

_NET_CACHE_AT = 0.0
_LOCAL_IPS_CACHE = frozenset(("127.0.0.1",))
_BCAST_TARGETS_CACHE = ("255.255.255.255", "127.0.0.1")


def _disable_connreset(sock):
    """Ignore Windows WSAECONNRESET from ICMP Port Unreachable on UDP."""
    if os.name == "nt" and hasattr(sock, "ioctl"):
        try:
            sock.ioctl(0x9800000C, False)
        except (AttributeError, OSError, ValueError):
            pass


def _acquire_lan_multicast_lock():
    try:
        from mobile import acquire_multicast_lock as _acq
        return bool(_acq("acaristan_lan"))
    except Exception:
        return False


def _release_lan_multicast_lock():
    try:
        from mobile import release_multicast_lock as _rel
        _rel()
    except Exception:
        pass


def _refresh_net_cache():
    global _NET_CACHE_AT, _LOCAL_IPS_CACHE, _BCAST_TARGETS_CACHE
    now = time.monotonic()
    if _NET_CACHE_AT and (now - _NET_CACHE_AT) < 10.0:
        return
    _NET_CACHE_AT = now
    local_ips = {"127.0.0.1"}
    bcasts = ["255.255.255.255"]
    for target in (("192.0.2.1", 80), ("192.168.0.1", 80), ("10.255.255.255", 1)):
        try:
            probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                probe.connect(target)
                ip = probe.getsockname()[0]
                if ip and not ip.startswith("127.") and ip != "0.0.0.0":
                    local_ips.add(ip)
                    break
            finally:
                probe.close()
        except OSError:
            continue
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip:
                local_ips.add(ip)
    except OSError:
        pass
    for ip in sorted(local_ips):
        if ip.startswith("127.") or ip.startswith("169.254.") or ip == "0.0.0.0":
            continue
        parts = ip.split(".")
        if len(parts) == 4:
            sub = "%s.%s.%s.255" % (parts[0], parts[1], parts[2])
            if sub not in bcasts:
                bcasts.append(sub)
    bcasts.append("127.0.0.1")
    _LOCAL_IPS_CACHE = frozenset(local_ips)
    _BCAST_TARGETS_CACHE = tuple(bcasts)


def local_ipv4s():
    """Cached set of local IPv4 addresses on this machine."""
    _refresh_net_cache()
    return _LOCAL_IPS_CACHE


def is_local_ip(ip):
    """True if *ip* belongs to this machine (loopback or local adapter)."""
    if not ip:
        return False
    return ip == "127.0.0.1" or ip in local_ipv4s()


def _broadcast_targets():
    _refresh_net_cache()
    return _BCAST_TARGETS_CACHE


def note_room_closed(room_id):
    """Tombstone a closed room_id so late UDP copies cannot resurrect it."""
    if room_id:
        _CLOSED_ROOM_IDS[str(room_id)[:24]] = time.monotonic() + _CLOSED_TOMBSTONE_S


def discover_master(timeout=1.5, broadcast_addr="255.255.255.255"):
    """Broadcast a probe and return (host, port) of the first master that answers.

    Returns None if nothing answers within ``timeout``. This is best-effort
    by design: a player with no LAN master simply gets None and falls back
    to the configured host.

    Note this does not work on every network -- a router that blocks
    broadcast, a VPN, or a subnet that does not route 255.255.255.255 will
    all make it silently return None. That is expected and harmless.
    """
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        _disable_connreset(sock)
        sock.settimeout(timeout)
    except OSError:
        return None

    try:
        targets = (_broadcast_targets()
                   if broadcast_addr == "255.255.255.255"
                   else (broadcast_addr,))
        for dest in targets:
            try:
                sock.sendto(P.DISCOVERY_MAGIC, (dest, P.DISCOVERY_PORT))
            except OSError:
                pass
        deadline = time.monotonic() + max(0.02, float(timeout))
        while True:
            rem = deadline - time.monotonic()
            if rem <= 0.0:
                return None
            sock.settimeout(rem)
            try:
                data, addr = sock.recvfrom(512)
            except ConnectionResetError:
                continue
            except (socket.timeout, OSError):
                return None
            if not data.startswith(P.DISCOVERY_REPLY):
                continue
            # Reply format: DISCOVERY_REPLY + ":port"
            tail = data[len(P.DISCOVERY_REPLY):].decode("ascii", "replace")
            if tail.startswith(":"):
                tail = tail[1:]
            try:
                port = int(tail)
            except ValueError:
                port = P.DEFAULT_MASTER_PORT
            return (addr[0], port)
    finally:
        sock.close()


class LanRoomBroadcaster(object):
    """Non-blocking UDP beacon + active-probe responder for a hosted lobby."""

    INTERVAL = 0.35

    def __init__(self):
        self.room_id = secrets.token_hex(6)
        self._sock = None
        self._probe_sock = None
        self._probe_failed = False
        self._last = 0.0
        self._seq = 0
        self._last_key = None
        self._last_port = None
        self._has_mcast_lock = False

    def _ensure(self):
        opened = False
        if self._sock is None:
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                _disable_connreset(s)
                s.setblocking(False)
                self._sock = s
                opened = True
            except OSError:
                self._sock = None
        if self._probe_sock is None and not self._probe_failed:
            try:
                ps = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                ps.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                _disable_connreset(ps)
                ps.bind(("", LAN_PROBE_PORT))
                ps.setblocking(False)
                self._probe_sock = ps
                opened = True
            except OSError:
                self._probe_failed = True
                self._probe_sock = None
        if opened and not self._has_mcast_lock:
            self._has_mcast_lock = _acquire_lan_multicast_lock()
        return self._sock

    def _encode_beacon(self, name, host_nick, map_name, mode_name, cur, max_p,
                       port, token, code, machine, phase, now):
        self._seq += 1
        return LAN_ROOM_MAGIC + json.dumps({
            "room_id": self.room_id,
            "instance": _INSTANCE_ID,
            "machine": str(machine or "")[:24],
            "phase": str(phase or "lobby")[:16],
            "seq": self._seq,
            "name": str(name)[:48],
            "host": str(host_nick)[:24],
            "map": str(map_name)[:20],
            "mode": str(mode_name)[:12],
            "cur": int(cur),
            "max": int(max_p),
            "port": int(port),
            "token": str(token)[:16],
            "code": str(code)[:48],
            "ts": round(now, 3),
        }, separators=(",", ":")).encode("utf-8")

    def tick(self, *, name, host_nick, map_name, mode_name, cur, max_p, port,
             token="", code="", machine="", phase="lobby"):
        now = time.monotonic()
        sock = self._ensure()
        if sock is None:
            return
        self._last_port = int(port)

        # Answer active scanner probes immediately (1-frame discovery latency).
        probers = []
        if self._probe_sock is not None:
            for _ in range(32):
                try:
                    data, addr = self._probe_sock.recvfrom(256)
                except ConnectionResetError:
                    continue
                except (BlockingIOError, OSError):
                    break
                if data.startswith(LAN_ROOM_PROBE_MAGIC):
                    probers.append(addr)

        state_key = (name, host_nick, map_name, mode_name, int(cur), int(max_p),
                     int(port), str(token), str(phase))
        need_bcast = (self._last == 0.0
                      or state_key != self._last_key
                      or (now - self._last) >= self.INTERVAL)
        if not need_bcast and not probers:
            return

        payload = self._encode_beacon(
            name, host_nick, map_name, mode_name, cur, max_p,
            port, token, code, machine, phase, now,
        )
        if probers:
            seen_addr = set()
            for addr in probers:
                if addr in seen_addr:
                    continue
                seen_addr.add(addr)
                try:
                    sock.sendto(payload, addr)
                except OSError:
                    pass
        if need_bcast:
            self._last = now
            self._last_key = state_key
            for dest in _broadcast_targets():
                try:
                    sock.sendto(payload, (dest, LAN_ROOM_PORT))
                except OSError:
                    pass

    def send_bye(self):
        """Broadcast immediate withdrawal so browsers drop this room at once."""
        if self._last_port is None:
            return
        note_room_closed(self.room_id)
        sock = self._sock
        if sock is None:
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                _disable_connreset(sock)
                sock.setblocking(False)
                self._sock = sock
            except OSError:
                return
        payload = LAN_ROOM_BYE_MAGIC + json.dumps({
            "room_id": self.room_id,
            "instance": _INSTANCE_ID,
            "port": int(self._last_port),
        }, separators=(",", ":")).encode("utf-8")
        for _ in range(2):
            for dest in _broadcast_targets():
                try:
                    sock.sendto(payload, (dest, LAN_ROOM_PORT))
                except OSError:
                    pass
        self._last_port = None

    def close(self):
        try:
            self.send_bye()
        except Exception:
            pass
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        if self._probe_sock is not None:
            try:
                self._probe_sock.close()
            except OSError:
                pass
            self._probe_sock = None
        self._probe_failed = False
        self._last_key = None
        self._last = 0.0
        if self._has_mcast_lock:
            self._has_mcast_lock = False
            _release_lan_multicast_lock()

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass


class LanRoomScanner(object):
    """Non-blocking UDP listener discovering real hosted rooms on the LAN."""

    TTL = 1.4
    STALE_IDLE_S = 1.0
    PROBE_INTERVAL = 1.0

    def __init__(self):
        self._sock = None
        self._probe_sock = None
        self._failed = False
        self._probe_failed = False
        self._rooms = {}       # room_key -> dict
        self._closed = {}      # room_id -> monotonic expiry
        self._last_poll = 0.0
        self._last_probe = 0.0
        self._has_mcast_lock = False

    def _ensure(self):
        opened = False
        if self._sock is None and not self._failed:
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                _disable_connreset(s)
                s.bind(("", LAN_ROOM_PORT))
                s.setblocking(False)
                self._sock = s
                opened = True
            except OSError:
                self._failed = True
                self._sock = None
        if self._probe_sock is None and not self._probe_failed:
            try:
                ps = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                ps.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                _disable_connreset(ps)
                ps.bind(("", 0))
                ps.setblocking(False)
                self._probe_sock = ps
                opened = True
            except OSError:
                self._probe_failed = True
                self._probe_sock = None
        if opened:
            if not self._has_mcast_lock:
                self._has_mcast_lock = _acquire_lan_multicast_lock()
            self.probe(force=True)
        return self._sock is not None or self._probe_sock is not None

    def probe(self, force=False):
        """Broadcast an active LAN room query so live hosts reply immediately."""
        now = time.monotonic()
        if not force and (now - self._last_probe) < 0.25:
            return False
        if self._probe_sock is None and not self._probe_failed:
            self._ensure()
        ps = self._probe_sock
        if ps is None:
            return False
        self._last_probe = now
        sent = False
        for dest in _broadcast_targets():
            try:
                ps.sendto(LAN_ROOM_PROBE_MAGIC, (dest, LAN_PROBE_PORT))
                sent = True
            except OSError:
                pass
        return sent

    def mark_closed(self, room_id, ip=None, port=None):
        """Immediately drop a withdrawn room and tombstone its room_id."""
        now = time.monotonic()
        if room_id:
            rid = str(room_id)[:24]
            self._closed[rid] = now + _CLOSED_TOMBSTONE_S
            self._rooms.pop(rid, None)
        if ip is not None and port is not None:
            for k, v in list(self._rooms.items()):
                if v.get("ip") == ip and v.get("port") == port:
                    self._rooms.pop(k, None)
        elif port is not None and room_id:
            for k, v in list(self._rooms.items()):
                if v.get("room_id") == room_id:
                    self._rooms.pop(k, None)

    def _discard_socket_backlog(self):
        for sock in (self._sock, self._probe_sock):
            if sock is None:
                continue
            for _ in range(512):
                try:
                    sock.recvfrom(1024)
                except ConnectionResetError:
                    continue
                except (BlockingIOError, OSError):
                    break

    def flush_and_probe(self, clear_rooms=True):
        """Drop unread OS backlog + stale rooms and send an immediate probe."""
        if clear_rooms:
            self._rooms.clear()
        if self._ensure():
            self._discard_socket_backlog()
        self._last_poll = time.monotonic()
        self.probe(force=True)

    def _is_closed(self, room_id, now):
        if not room_id:
            return False
        exp = self._closed.get(room_id)
        if exp is not None and exp > now:
            return True
        exp_g = _CLOSED_ROOM_IDS.get(room_id)
        return exp_g is not None and exp_g > now

    def _consume_packet(self, data, addr, now):
        if data.startswith(LAN_ROOM_BYE_MAGIC):
            try:
                obj = json.loads(data[len(LAN_ROOM_BYE_MAGIC):].decode("utf-8", "replace"))
            except (ValueError, TypeError):
                return
            if isinstance(obj, dict):
                rid = str(obj.get("room_id", ""))[:24]
                try:
                    port = int(obj.get("port", 0)) or None
                except (TypeError, ValueError):
                    port = None
                self.mark_closed(rid, ip=addr[0], port=port)
            return
        if not data.startswith(LAN_ROOM_MAGIC):
            return
        try:
            obj = json.loads(data[len(LAN_ROOM_MAGIC):].decode("utf-8", "replace"))
        except (ValueError, TypeError):
            return
        if not isinstance(obj, dict):
            return
        phase = str(obj.get("phase") or "lobby")[:16]
        if phase != "lobby":
            rid = str(obj.get("room_id", ""))[:24]
            if rid:
                self.mark_closed(rid, ip=addr[0])
            return
        rid = str(obj.get("room_id", ""))[:24]
        if self._is_closed(rid, now):
            return
        try:
            port = int(obj.get("port", 27017))
            cur = max(1, int(obj.get("cur", 1)))
            mx = max(2, min(8, int(obj.get("max", 4))))
        except (TypeError, ValueError):
            return
        if not (1 <= port <= 65535):
            return
        ip = addr[0]
        token = str(obj.get("token", ""))[:16]
        join_addr = "%s:%d@%s" % (ip, port, token) if token else "%s:%d" % (ip, port)
        key = rid or (ip, port)
        # Deduplicate same room_id arriving on both 127.0.0.1 and LAN IP: keep
        # a single entry and prefer a real LAN IP over loopback if already seen.
        prev = self._rooms.get(key)
        if prev is not None and ip == "127.0.0.1" and prev.get("ip") != "127.0.0.1":
            ip = prev["ip"]
            join_addr = prev["join_addr"]
        self._rooms[key] = {
            "source": "LAN",
            "room_id": rid,
            "instance": str(obj.get("instance", ""))[:24],
            "machine": str(obj.get("machine", ""))[:24],
            "name": str(obj.get("name") or "LAN OPERATION")[:48],
            "host": str(obj.get("host") or "OPERATOR")[:24],
            "map": str(obj.get("map") or "yard")[:20],
            "mode": str(obj.get("mode") or "TDM")[:12],
            "cur": cur,
            "max": mx,
            "ping": 2 if ip == "127.0.0.1" else 6,
            "ip": ip,
            "port": port,
            "token": token,
            "join_addr": join_addr,
            "seen": now,
        }

    def poll(self):
        """Drain any pending room beacons and expire stale entries."""
        now = time.monotonic()
        has_sock = self._ensure()
        # If the scanner sat un-polled (e.g. while in a match), discard any
        # stale packets queued in the OS receive buffer and re-probe live hosts.
        if self._last_poll > 0.0 and (now - self._last_poll) > self.STALE_IDLE_S:
            self._rooms.clear()
            if has_sock:
                self._discard_socket_backlog()
            self._last_poll = now
            self.probe(force=True)
            return
        self._last_poll = now
        if has_sock:
            for sock in (self._sock, self._probe_sock):
                if sock is None:
                    continue
                for _ in range(256):
                    try:
                        data, addr = sock.recvfrom(1024)
                    except ConnectionResetError:
                        continue
                    except (BlockingIOError, OSError):
                        break
                    self._consume_packet(data, addr, now)
            if (now - self._last_probe) >= self.PROBE_INTERVAL:
                self.probe(force=False)
        dead = [k for k, v in self._rooms.items() if now - v["seen"] > self.TTL]
        for k in dead:
            self._rooms.pop(k, None)
        for rid in [k for k, exp in self._closed.items() if exp <= now]:
            self._closed.pop(rid, None)
        for rid in [k for k, exp in _CLOSED_ROOM_IDS.items() if exp <= now]:
            _CLOSED_ROOM_IDS.pop(rid, None)

    def rooms(self, *, ignore_self_instance=True, ignore_local=False,
              ignore_machine=""):
        """Return snapshot list of live LAN room dicts, sorted by name."""
        self.poll()
        out = []
        for rm in self._rooms.values():
            if ignore_self_instance and rm.get("instance") == _INSTANCE_ID:
                continue
            if ignore_machine and rm.get("machine") == ignore_machine:
                continue
            if ignore_local and is_local_ip(rm.get("ip", "")):
                continue
            out.append(rm)
        return sorted(out, key=lambda r: (r["name"], r["ip"], r["port"]))

    def clear(self):
        self._rooms.clear()

    def close(self):
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        if self._probe_sock is not None:
            try:
                self._probe_sock.close()
            except OSError:
                pass
            self._probe_sock = None
        self._rooms.clear()
        self._closed.clear()
        self._last_poll = 0.0
        self._last_probe = 0.0
        self._failed = False
        self._probe_failed = False
        if self._has_mcast_lock:
            self._has_mcast_lock = False
            _release_lan_multicast_lock()

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass


# Process-wide shared scanner so ui/mp and ui/match_screen never bind two
# competing UDP 27018 sockets on Windows.
_SHARED_SCANNER = None


def has_shared_lan_scanner():
    return _SHARED_SCANNER is not None


def shared_lan_scanner():
    global _SHARED_SCANNER
    if _SHARED_SCANNER is None:
        _SHARED_SCANNER = LanRoomScanner()
    return _SHARED_SCANNER


def close_shared_lan_scanner():
    global _SHARED_SCANNER
    if _SHARED_SCANNER is not None:
        _SHARED_SCANNER.close()
        _SHARED_SCANNER = None
