"""Lightweight Reliable-UDP channel multiplexed onto the live match UDP socket.

Why this exists
---------------
Gameplay snapshots and player inputs already run at 60 Hz over direct P2P UDP,
but hitmarkers, kills, wounds, 3D shots (T_EVENTS), weapon switches (T_ACTION),
buy-menu purchases (T_BUY), team picks, chat, and match state (T_MATCH_STATE)
used to remain on TCP. Whenever TCP ran through a remote signaling relay
(Pinggy / bore), those combat events suffered 250-300 ms relay lag even after
direct P2P UDP had punched straight between the two players at 10-20 ms.

This module adds an ultra-low-latency reliable lane directly on top of the
existing token-authenticated UDP socket:
  * Immediate send (calls ``sock.sendto`` on the spot, zero frame queueing).
  * Immediate compact ACK + 32-bit piggybacked ACK bitmask.
  * Adaptive fast retransmit (~20-35 ms on a 10-20 ms P2P link).
  * Automatic MTU-safe fragmentation/reassembly for large ``match_state``
    packets so no datagram ever exceeds ``UDP.MAX_DATAGRAM_BYTES`` (1200 B).
  * Sequence deduplication with immediate out-of-order delivery (zero TCP
    head-of-line blocking) and newest-wins coalescing for ``match_state``.

Stdlib-only, thread-safe (shared by ``UdpEndpointWorker`` rx and main tx).
"""

import json
import threading
import time

from net import protocol as P
from net import udp_transport as UDP

T_RDATA = "rd"
T_RACK = "ra"

# Leave headroom inside 1200 B for outer JSON envelope, token, seq, and ack.
_FRAG_SLICE_BYTES = 820
_MAX_FRAGS = 16
_MAX_INFLIGHT = 64
_MAX_AGE_S = 5.0
_MIN_RETX_S = 0.022
_MAX_RETX_S = 0.140
_RX_SEEN_CAP = 256
_FRAG_TTL_S = 4.0


def _seq_after(a, b):
    d = (int(a) - int(b)) & 0xFFFFFFFF
    return 0 < d < 0x80000000


def _seq_diff(a, b):
    """Signed wrap-safe distance a - b."""
    d = (int(a) - int(b)) & 0xFFFFFFFF
    return d - 0x100000000 if d >= 0x80000000 else d


def is_rudp_packet(raw):
    """True when decoded dict *raw* is a reliable-UDP data or ack frame."""
    return isinstance(raw, dict) and raw.get("t") in (T_RDATA, T_RACK)


class ReliableUdpChannel(object):
    """Per-peer reliable message channel over an authenticated UDP socket."""

    def __init__(self, token):
        self.token = P.clean_token(token)
        self._lock = threading.Lock()
        self._next_seq = 1
        self._next_gid = 1
        # seq -> [encoded_bytes, first_sent_at, last_sent_at, msg_kind]
        self._unacked = {}
        # Receive tracking for piggybacked ACK + duplicate suppression.
        self._rx_latest = 0
        self._rx_mask = 0
        self._rx_seen = set()
        self._rx_seen_order = []
        # Fragment reassembly: gid -> [created_at, total, {idx: str_chunk}]
        self._frags = {}
        self._delivered_gids = set()
        self._delivered_gids_order = []
        # Coalesce stale retransmitted match_state payloads.
        self._latest_ms_seq = 0
        # Counters for diagnostics / tests.
        self.tx_packets = 0
        self.tx_retransmits = 0
        self.rx_packets = 0

    def _ack_fields_locked(self):
        return self._rx_latest, self._rx_mask

    def _apply_ack_locked(self, ack, mask):
        if not isinstance(ack, int) or isinstance(ack, bool) or ack <= 0:
            return
        mask = int(mask) & 0xFFFFFFFF if isinstance(mask, int) and not isinstance(mask, bool) else 0
        for seq in list(self._unacked):
            diff = _seq_diff(ack, seq)
            if diff == 0:
                self._unacked.pop(seq, None)
            elif 1 <= diff <= 32 and (mask & (1 << (diff - 1))):
                self._unacked.pop(seq, None)
            elif diff > 32:
                # Peer moved far past this seq; avoid leaking ancient state.
                self._unacked.pop(seq, None)

    def _record_rx_seq_locked(self, seq):
        """Record inbound *seq*; return True if newly seen, False if duplicate."""
        if seq in self._rx_seen:
            return False
        self._rx_seen.add(seq)
        self._rx_seen_order.append(seq)
        if len(self._rx_seen_order) > _RX_SEEN_CAP:
            old = self._rx_seen_order.pop(0)
            self._rx_seen.discard(old)

        if self._rx_latest == 0:
            self._rx_latest = seq
            self._rx_mask = 0
        elif _seq_after(seq, self._rx_latest):
            shift = _seq_diff(seq, self._rx_latest)
            if shift >= 32:
                self._rx_mask = 0
            else:
                self._rx_mask = ((self._rx_mask << shift) | (1 << (shift - 1))) & 0xFFFFFFFF
            self._rx_latest = seq
        else:
            back = _seq_diff(self._rx_latest, seq)
            if 1 <= back <= 32:
                self._rx_mask |= (1 << (back - 1))
        return True

    def _send_ack_only(self, sock, addr, ack, mask):
        if sock is None or addr is None or not self.token:
            return
        pkt = UDP.encode_datagram({
            "t": T_RACK,
            "u": self.token,
            "a": ack,
            "m": mask,
        })
        if pkt is not None:
            try:
                sock.sendto(pkt, addr)
            except OSError:
                pass

    def _pack_frames_locked(self, obj):
        """Build 1+ encoded UDP datagrams for *obj*, fragmenting if > MTU."""
        ack, mask = self._ack_fields_locked()
        kind = obj.get("t") if isinstance(obj, dict) else None
        seq = self._next_seq
        frame = {
            "t": T_RDATA,
            "u": self.token,
            "s": seq,
            "a": ack,
            "m": mask,
            "p": obj,
        }
        encoded = UDP.encode_datagram(frame)
        if encoded is not None:
            self._next_seq = ((seq + 1) & 0xFFFFFFFF) or 1
            return [(seq, encoded, kind)]

        # Payload exceeds single datagram MTU (e.g. full 8-player match_state):
        # split its compact JSON string across independently-ACKed fragments.
        try:
            body = json.dumps(obj, separators=(",", ":"), ensure_ascii=True)
        except (TypeError, ValueError, OverflowError):
            return []
        chunks = [body[i:i + _FRAG_SLICE_BYTES]
                  for i in range(0, len(body), _FRAG_SLICE_BYTES)]
        if not chunks or len(chunks) > _MAX_FRAGS:
            return []
        gid = self._next_gid
        self._next_gid = ((gid + 1) & 0xFFFFFFFF) or 1
        total = len(chunks)
        out = []
        for idx, chunk in enumerate(chunks):
            s = self._next_seq
            self._next_seq = ((s + 1) & 0xFFFFFFFF) or 1
            f_pkt = UDP.encode_datagram({
                "t": T_RDATA,
                "u": self.token,
                "s": s,
                "a": ack,
                "m": mask,
                "fg": [gid, idx, total],
                "d": chunk,
            })
            if f_pkt is None:
                return []
            out.append((s, f_pkt, kind))
        return out

    def send(self, obj, sock, addr, now=None):
        """Send *obj* reliably over *sock* to *addr* immediately. -> bool."""
        if sock is None or addr is None or not self.token or not isinstance(obj, dict):
            return False
        now = time.monotonic() if now is None else float(now)
        kind = obj.get("t")
        with self._lock:
            # New match_state supersedes any still-unacked older match_state.
            if kind == P.T_MATCH_STATE and "session_phase" not in obj:
                for old_s in [s for s, entry in self._unacked.items()
                              if entry[3] == P.T_MATCH_STATE]:
                    self._unacked.pop(old_s, None)
            frames = self._pack_frames_locked(obj)
            if not frames:
                return False
            while len(self._unacked) + len(frames) > _MAX_INFLIGHT:
                oldest = min(self._unacked, key=lambda s: self._unacked[s][1])
                self._unacked.pop(oldest, None)
            for seq, data, fkind in frames:
                self._unacked[seq] = [data, now, now, fkind]
                self.tx_packets += 1
        sent_all = True
        for _seq, data, _fkind in frames:
            try:
                sock.sendto(data, addr)
            except OSError:
                sent_all = False
        return sent_all

    def pump_retransmit(self, sock, addr, now=None, rtt_ms=None):
        """Retransmit unacked reliable packets whose adaptive timer elapsed."""
        if sock is None or addr is None or not self.token:
            return 0
        now = time.monotonic() if now is None else float(now)
        if rtt_ms is not None and rtt_ms > 0:
            interval = max(_MIN_RETX_S, min(_MAX_RETX_S, (float(rtt_ms) / 1000.0) * 1.5))
        else:
            interval = 0.032
        due = []
        with self._lock:
            for seq in list(self._unacked):
                entry = self._unacked[seq]
                if now - entry[1] > _MAX_AGE_S:
                    self._unacked.pop(seq, None)
                    continue
                if now - entry[2] >= interval:
                    entry[2] = now
                    due.append(entry[0])
                    self.tx_retransmits += 1
            # Prune abandoned partial fragment groups.
            for gid in list(self._frags):
                if now - self._frags[gid][0] > _FRAG_TTL_S:
                    self._frags.pop(gid, None)
        sent = 0
        for data in due:
            try:
                sock.sendto(data, addr)
                sent += 1
            except OSError:
                break
        return sent

    def on_packet(self, raw, sock, addr, now=None):
        """Process one decoded RUDP frame. Returns list of newly delivered payloads."""
        if not isinstance(raw, dict):
            return []
        kind = raw.get("t")
        if kind not in (T_RDATA, T_RACK):
            return []
        if not UDP.token_matches(raw.get("u"), self.token):
            return []
        now = time.monotonic() if now is None else float(now)
        ack = raw.get("a", 0)
        mask = raw.get("m", 0)

        delivered = []
        reply_ack = None
        with self._lock:
            self._apply_ack_locked(ack, mask)
            if kind == T_RACK:
                return []
            seq = raw.get("s")
            if (not isinstance(seq, int) or isinstance(seq, bool)
                    or not 1 <= seq <= 0xFFFFFFFF):
                return []
            self.rx_packets += 1
            is_new = self._record_rx_seq_locked(seq)
            reply_ack = self._ack_fields_locked()
            if is_new:
                payload = raw.get("p")
                if isinstance(payload, dict):
                    delivered.append((seq, payload))
                else:
                    fg = raw.get("fg")
                    chunk = raw.get("d")
                    if (isinstance(fg, (list, tuple)) and len(fg) == 3
                            and isinstance(chunk, str)):
                        try:
                            gid, idx, total = int(fg[0]), int(fg[1]), int(fg[2])
                        except (TypeError, ValueError):
                            gid, idx, total = 0, -1, 0
                        if (gid > 0 and 1 <= total <= _MAX_FRAGS
                                and 0 <= idx < total
                                and gid not in self._delivered_gids):
                            grp = self._frags.get(gid)
                            if grp is None or grp[1] != total:
                                grp = [now, total, {}]
                                self._frags[gid] = grp
                            grp[2][idx] = chunk
                            if len(grp[2]) == total:
                                self._frags.pop(gid, None)
                                self._delivered_gids.add(gid)
                                self._delivered_gids_order.append(gid)
                                if len(self._delivered_gids_order) > 128:
                                    self._delivered_gids.discard(
                                        self._delivered_gids_order.pop(0))
                                joined = "".join(grp[2][i] for i in range(total))
                                try:
                                    obj = json.loads(joined)
                                except ValueError:
                                    obj = None
                                if isinstance(obj, dict):
                                    delivered.append((seq, obj))

            # Filter out obsolete retransmitted partial match_state frames.
            out = []
            for pseq, obj in delivered:
                if obj.get("t") == P.T_MATCH_STATE and "session_phase" not in obj:
                    if self._latest_ms_seq and not _seq_after(pseq, self._latest_ms_seq):
                        continue
                    self._latest_ms_seq = pseq
                out.append(obj)

        # Send immediate ACK outside the lock so the sender clears in 1 RTT.
        if reply_ack is not None:
            self._send_ack_only(sock, addr, reply_ack[0], reply_ack[1])
        return out

    def pending_count(self):
        with self._lock:
            return len(self._unacked)
