"""Unit tests for short room codes and UDP rendezvous/relay (net/udp_relay + tools/mp_udp_relay)."""

import os
import socket
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import mp_udp_relay as SRV
from net import roomcode
from net import udp_punch
from net import udp_relay as UR


class TestUdpRelayUnit(unittest.TestCase):
    def test_short_code_normalization(self):
        self.assertEqual(UR.normalize_short_code("KRAP-8K3P"), "8K3P")
        self.assertEqual(UR.normalize_short_code("8k 3p"), "8K3P")
        self.assertEqual(UR.normalize_short_code("r12-iloU"), "1100")
        self.assertTrue(UR.is_short_code("ACAR-9F2A"))
        # Must NOT match addresses, @TOKEN strings, or 11-char legacy codes.
        self.assertFalse(UR.is_short_code("127.0.0.1:27017"))
        self.assertFalse(UR.is_short_code("KRAP-8K3P@ABCD1234"))
        legacy = roomcode.encode("82.78.75.76", 27017, prefix="KRAP")
        self.assertFalse(UR.is_short_code(legacy))

    def test_compact_serverless_room_codes(self):
        # 1. bore.pub + full 32-bit token -> 12 symbols ("XXXXXX-XXXXXX", 13 chars)
        bc = roomcode.encode_compact("bore.pub", 34567, "9F3A12BC")
        self.assertEqual(len(bc), 13)
        self.assertEqual(roomcode.decode_compact(bc), ("bore.pub", 34567, "9F3A12BC"))
        self.assertIsNone(roomcode.decode(bc))
        self.assertFalse(UR.is_short_code(bc))

        # 2. Direct IPv4 on default port 27017 -> 15 symbols (17 chars vs 26 chars)
        dc = roomcode.encode_compact("82.78.75.76", 27017, "DEADBEEF")
        self.assertEqual(len(dc), 17)
        self.assertEqual(roomcode.decode_compact(dc), ("82.78.75.76", 27017, "DEADBEEF"))
        self.assertIsNone(roomcode.decode(dc))
        # Case/space/dash insensitive.
        self.assertEqual(
            roomcode.decode_compact(dc.lower().replace("-", " ")),
            ("82.78.75.76", 27017, "DEADBEEF"),
        )

        # 3. Direct IPv4 on custom port -> 18 symbols (20 chars vs 26 chars)
        cc = roomcode.encode_compact("82.78.75.76", 31234, "00112233")
        self.assertEqual(len(cc), 20)
        self.assertEqual(roomcode.decode_compact(cc), ("82.78.75.76", 31234, "00112233"))
        self.assertIsNone(roomcode.decode(cc))

        # 4. Typo detection rejects modified checksum/symbol.
        bad = bc[:-1] + ("0" if bc[-1] != "0" else "1")
        self.assertIsNone(roomcode.decode_compact(bad))

        # 5. Legacy 11-symbol codes are not mistaken for compact codes.
        legacy = roomcode.encode("82.78.75.76", 27017, prefix="KRAP")
        self.assertIsNone(roomcode.decode_compact(legacy))
        self.assertEqual(roomcode.decode(legacy), ("82.78.75.76", 27017))

        # 6. Pinggy free hostnames (<letters>-a-b-c-d.run.pinggy-free.link) pack to 24 symbols (27 chars vs 55).
        pc = roomcode.encode_compact("thjon-86-120-159-12.run.pinggy-free.link", 38831, "9553D041")
        self.assertEqual(len(pc), 27)
        self.assertEqual(
            roomcode.decode_compact(pc),
            ("thjon-86-120-159-12.run.pinggy-free.link", 38831, "9553D041"),
        )
        self.assertIsNone(roomcode.decode(pc))
        # Typo detection rejects modified Pinggy code.
        pbad = pc[:-1] + ("0" if pc[-1] != "0" else "1")
        self.assertIsNone(roomcode.decode_compact(pbad))

        # 7. Arbitrary DNS hostnames return "" so callers keep host:port@TOKEN.
        self.assertEqual(roomcode.encode_compact("random.example.org", 41234, "9F3A12BC"), "")

    def test_relay_framing_disjoint_from_json_and_stun(self):
        payload = b'{"t":"snap","tick":12}'
        wrapped = UR.wrap_relay(0x12345678, payload)
        self.assertTrue(UR.is_relay_packet(wrapped))
        self.assertFalse(udp_punch.is_stun_packet(wrapped))
        self.assertIsNone(UR.decode_control(wrapped))
        self.assertEqual(UR.unwrap_relay(wrapped), (0x12345678, payload))
        self.assertFalse(UR.is_relay_packet(payload))

    def test_configured_relay_addr_env_and_fallback(self):
        old = os.environ.get(UR.ENV_RELAY)
        try:
            os.environ.pop(UR.ENV_RELAY, None)
            self.assertIsNone(UR.configured_relay_addr(""))
            self.assertEqual(UR.configured_relay_addr("relay.example"), ("relay.example", UR.DEFAULT_RELAY_PORT))
            self.assertEqual(UR.configured_relay_addr("relay.example:29000"), ("relay.example", 29000))
            os.environ[UR.ENV_RELAY] = "127.0.0.1:27123"
            self.assertEqual(UR.configured_relay_addr("ignored:9999"), ("127.0.0.1", 27123))
            os.environ[UR.ENV_RELAY] = "off"
            self.assertIsNone(UR.configured_relay_addr("relay.example:29000"))
        finally:
            if old is None:
                os.environ.pop(UR.ENV_RELAY, None)
            else:
                os.environ[UR.ENV_RELAY] = old

    def test_end_to_end_register_match_relay_and_unregister(self):
        srv = SRV.UdpRendezvousServer(host="127.0.0.1", port=0)
        port = srv.start()
        relay_addr = ("127.0.0.1", port)

        host_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        client_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        stranger_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        for s in (host_sock, client_sock, stranger_sock):
            s.bind(("127.0.0.1", 0))
            s.settimeout(0.5)

        try:
            # 1. Host registers and receives a short 4-symbol code.
            client = UR.UdpRelayClient(relay_addr, host_sock, prefix="KRAP", token="DEADBEEF")
            self.assertTrue(client.pump(candidates=[("127.0.0.1", host_sock.getsockname()[1])], now=100.0))
            srv.pump_once(0.2)
            data, addr = host_sock.recvfrom(2048)
            ctrl = UR.decode_control(data)
            self.assertIsNotNone(ctrl)
            self.assertTrue(client.handle_control(ctrl, addr))
            self.assertTrue(client.registered)
            self.assertTrue(client.full_code.startswith("KRAP-"))
            self.assertEqual(len(client.full_code), 9)  # "KRAP-XXXX"

            # 2. Client looks up the short code.
            req = UR.encode_control({
                "t": UR.T_RJOIN,
                "code": client.full_code,
                "c": [["127.0.0.1", client_sock.getsockname()[1]]],
            })
            client_sock.sendto(req, relay_addr)
            srv.pump_once(0.2)

            # Client receives rmatch with token + route ID + host reflexive addr.
            c_data, c_addr = client_sock.recvfrom(2048)
            self.assertEqual(c_addr, relay_addr)
            rmatch = UR.decode_control(c_data)
            self.assertEqual(rmatch["t"], UR.T_RMATCH)
            self.assertEqual(rmatch["k"], "DEADBEEF")
            self.assertEqual(rmatch["pub"], ["127.0.0.1", host_sock.getsockname()[1]])
            rid = rmatch["rid"]
            self.assertGreater(rid, 0)

            # Host receives rpeer with matching route ID + joiner addr.
            h_data, h_addr = host_sock.recvfrom(2048)
            rpeer = UR.decode_control(h_data)
            self.assertTrue(client.handle_control(rpeer, h_addr))
            peers = client.pop_peers()
            self.assertEqual(len(peers), 1)
            self.assertEqual(peers[0][0], rid)

            # 3. Binary UDP relay forwarding works in both directions via RelaySendShim.
            c_shim = UR.RelaySendShim(client_sock, relay_addr, rid)
            h_shim = UR.RelaySendShim(host_sock, relay_addr, rid)

            c_shim.sendto(b'{"t":"in","s":1}', UR.relay_vaddr(rid))
            srv.pump_once(0.2)
            fwd, fwd_from = host_sock.recvfrom(2048)
            self.assertEqual(fwd_from, relay_addr)
            self.assertEqual(UR.unwrap_relay(fwd), (rid, b'{"t":"in","s":1}'))

            h_shim.sendto(b'{"t":"snap","k":2}', UR.relay_vaddr(rid))
            srv.pump_once(0.2)
            fwd2, _ = client_sock.recvfrom(2048)
            self.assertEqual(UR.unwrap_relay(fwd2), (rid, b'{"t":"snap","k":2}'))

            # 4. Stranger IP/port cannot spoof traffic onto the route.
            stranger_sock.sendto(UR.wrap_relay(rid, b"spoof"), relay_addr)
            self.assertEqual(srv.pump_once(0.1), 1)
            host_sock.settimeout(0.08)
            with self.assertRaises(socket.timeout):
                host_sock.recvfrom(2048)
            host_sock.settimeout(0.5)

            # 5. Host unregisters -> subsequent lookup returns rerr.
            client.unregister()
            srv.pump_once(0.2)
            client_sock.sendto(req, relay_addr)
            srv.pump_once(0.2)
            err_data, _ = client_sock.recvfrom(2048)
            err = UR.decode_control(err_data)
            self.assertEqual(err["t"], UR.T_RERR)
        finally:
            host_sock.close()
            client_sock.close()
            stranger_sock.close()
            srv.close()


if __name__ == "__main__":
    unittest.main()
