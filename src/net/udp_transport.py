"""Small, bounded helpers for the real-time match datagram channel.

Gameplay datagrams are intentionally disposable: each input replaces the
previous state and each snapshot is numbered by simulation tick. The reliable
TCP match socket remains the control channel and fallback when UDP cannot be
reached (for example through a TCP-only tunnel).
"""

import select
import socket
import threading

from net import protocol as P

# Stay below the common 1,280-byte IPv6 minimum MTU after IP/UDP headers.
# Large snapshots are sent over the reliable fallback rather than fragmented.
MAX_DATAGRAM_BYTES = 1200
MAX_DATAGRAMS_PER_PUMP = 64
MAX_INPUTS_PER_SECOND = 120.0
# Inputs one pump may take at once; covers a host frame hitch.
INPUT_BURST = 8.0
UDP_PROBE_INTERVAL = 0.5
UDP_STALE_SECONDS = 1.5
UDP_LOBBY_STALE_SECONDS = 4.0
UDP_FALLBACK_RETRY = 2.0


def tune_udp_socket(sock):
    """Best-effort low-latency buffer & DSCP EF QoS tuning on a UDP socket."""
    if sock is None:
        return
    for opt in (socket.SO_RCVBUF, socket.SO_SNDBUF):
        try:
            sock.setsockopt(socket.SOL_SOCKET, opt, 256 * 1024)
        except OSError:
            pass
    # DSCP EF (0xB8) hints routers/Wi-Fi WMM to prioritize real-time game UDP.
    try:
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_TOS, 0xB8)
    except OSError:
        pass


def encode_datagram(message):
    """Encode one JSON datagram, or return None rather than fragmenting it."""
    try:
        data = P.encode(message)
    except (TypeError, ValueError, OverflowError):
        return None
    return data if len(data) <= MAX_DATAGRAM_BYTES else None


def decode_datagram(data):
    """Decode a bounded datagram; malformed/oversized input is ignored."""
    if not isinstance(data, (bytes, bytearray)) or not data \
            or len(data) > MAX_DATAGRAM_BYTES:
        return None
    return P.decode(data)


def token_matches(candidate, expected):
    """Compare an assigned UDP token without timing-dependent string checks."""
    import hmac
    return bool(candidate and expected) and hmac.compare_digest(
        P.clean_token(candidate).encode("ascii"),
        P.clean_token(expected).encode("ascii"))


class UdpEndpointWorker(object):
    """Low-latency select() reader for match UDP sockets.

    Processes inbound datagrams (PING/PONG, STUN, SNAPSHOT, INPUT) as soon as
    they leave the NIC instead of waiting up to 16-33 ms for the next 60 Hz
    game-loop frame. Keeps an ``io_lock`` so main-thread pumps can drain
    synchronously without racing the thread.
    """

    def __init__(self, sock, on_packet, name="udp-io"):
        self._sock = sock
        self._on_packet = on_packet
        self.io_lock = threading.Lock()
        self._stop = False
        try:
            self._local_port = int(sock.getsockname()[1])
        except (AttributeError, OSError, ValueError, TypeError, IndexError):
            self._local_port = 0
        self._thread = threading.Thread(target=self._run, name=name, daemon=True)
        self._thread.start()

    def drain_once(self):
        """Non-blocking drain callable from either the worker or main thread."""
        sock = self._sock
        if sock is None:
            return False
        with self.io_lock:
            for _ in range(MAX_DATAGRAMS_PER_PUMP):
                try:
                    data, address = sock.recvfrom(MAX_DATAGRAM_BYTES + 1)
                except (BlockingIOError, InterruptedError):
                    break
                except ConnectionResetError:
                    continue
                except OSError:
                    return False
                if data:
                    self._on_packet(data, address)
        return True

    def _run(self):
        while not self._stop:
            sock = self._sock
            if sock is None:
                break
            try:
                ready, _, _ = select.select([sock], [], [], 0.02)
            except (OSError, ValueError):
                break
            if self._stop:
                break
            if ready and not self.drain_once():
                break

    def stop(self, join_timeout=0.25):
        self._stop = True
        if 1 <= self._local_port <= 65535 and self._sock is not None:
            try:
                poke = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                poke.sendto(b"", ("127.0.0.1", self._local_port))
                poke.close()
            except OSError:
                pass
        if self._thread.is_alive():
            self._thread.join(timeout=join_timeout)
        self._sock = None
