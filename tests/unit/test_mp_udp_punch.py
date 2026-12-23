"""Unit and loopback tests for STUN UDP hole-punching and TCP Wire improvements."""

import socket
import struct
import sys
import time
import unittest
from pathlib import Path

import pygame

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from net import match as M
from net import protocol as P
from net import telemetry as TEL
from net import udp_punch
from ui.match_screen import MatchScreen, Wire


def _fake_stun_reply(txid, ip, port, xor_mapped=True):
    ip_int = struct.unpack("!I", socket.inet_aton(ip))[0]
    if xor_mapped:
        attr_type = 0x0020
        val = struct.pack(
            "!BBHI", 0, 0x01,
            port ^ (udp_punch.STUN_MAGIC >> 16),
            ip_int ^ udp_punch.STUN_MAGIC,
        )
    else:
        attr_type = 0x0001
        val = struct.pack("!BBHI", 0, 0x01, port, ip_int)
    attr = struct.pack("!HH", attr_type, len(val)) + val
    hdr = struct.pack("!HHI", udp_punch.STUN_BINDING_RESPONSE,
                      len(attr), udp_punch.STUN_MAGIC) + txid
    return hdr + attr


class TestUdpPunchAndWire(unittest.TestCase):
    def test_stun_build_and_parse_xor_and_mapped(self):
        pkt, txid = udp_punch.build_stun_request()
        self.assertEqual(len(pkt), 20)
        self.assertTrue(udp_punch.is_stun_packet(pkt))
        self.assertFalse(udp_punch.is_stun_packet(b'{"t":"snap","k":1,"e":[]}'))

        rep_xor = _fake_stun_reply(txid, "203.0.113.42", 51234, xor_mapped=True)
        self.assertEqual(
            udp_punch.parse_stun_response(rep_xor, {txid}),
            ("203.0.113.42", 51234),
        )
        self.assertIsNone(udp_punch.parse_stun_response(rep_xor, {b"\x00" * 12}))

        rep_plain = _fake_stun_reply(txid, "198.51.100.9", 40123, xor_mapped=False)
        self.assertEqual(
            udp_punch.parse_stun_response(rep_plain, {txid}),
            ("198.51.100.9", 40123),
        )

    def test_protocol_udp_candidates_validation(self):
        raw = [
            ("203.0.113.10", 27017),
            ("203.0.113.10", 27017),  # duplicate
            ("not-an-ip.example", 27017),
            ("0.0.0.0", 27017),
            ("224.0.0.1", 27017),
            ("255.255.255.255", 27017),
            ("192.168.1.20", 0),
            ("192.168.1.20", 70000),
            ("192.168.1.20", True),
            ("192.168.1.20", 27017),
        ]
        msg = P.make_udp_candidates(raw)
        self.assertIsNotNone(msg)
        parsed = P.parse_udp_candidates(msg)
        self.assertEqual(parsed, (("203.0.113.10", 27017), ("192.168.1.20", 27017)))
        self.assertIsNone(P.parse_udp_candidates({"t": P.T_UDP_CAND, "c": [["0.0.0.0", 1]]}))

    def test_stun_puncher_symmetric_stride_prediction(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.bind(("127.0.0.1", 0))
            sock.setblocking(False)
            p = udp_punch.StunPuncher(sock, enable_stun=False)
            tx1, tx2 = b"1" * 12, b"2" * 12
            p._txids[tx1] = ("1.1.1.1", 3478)
            p._txids[tx2] = ("8.8.8.8", 19302)
            self.assertTrue(p.handle_packet(
                _fake_stun_reply(tx1, "203.0.113.7", 40000), ("1.1.1.1", 3478)))
            self.assertTrue(p.handle_packet(
                _fake_stun_reply(tx2, "203.0.113.7", 40002), ("8.8.8.8", 19302)))
            cands = p.candidates()
            self.assertIn(("203.0.113.7", 40000), cands)
            self.assertIn(("203.0.113.7", 40002), cands)
            self.assertIn(("203.0.113.7", 40004), cands)
            self.assertIn(("203.0.113.7", 40006), cands)
        finally:
            sock.close()

    def test_wire_priority_and_stale_budget(self):
        # Paced TCP input interval must never exceed MatchSession.INPUT_STALE_SECONDS.
        self.assertLess(Wire.MAX_SLOW * Wire.PACE_GAP[P.T_INPUT], M.INPUT_STALE_SECONDS)
        self.assertGreaterEqual(Wire.KERNEL_SNDBUF, 32 * 1024)

        a, b = socket.socketpair() if hasattr(socket, "socketpair") else (None, None)
        if a is None:
            srv = socket.socket()
            srv.bind(("127.0.0.1", 0))
            srv.listen(1)
            a = socket.create_connection(("127.0.0.1", srv.getsockname()[1]))
            b, _ = srv.accept()
            srv.close()
        try:
            a.setblocking(False)
            w = Wire(a)
            # Simulate a partially-written head frame followed by a queued snapshot.
            w.out.append([b'{"t":"snap","k":1,"e":[]}\n', 5, P.T_SNAPSHOT])
            w.out.append([b'{"t":"snap","k":2,"e":[]}\n', 0, P.T_SNAPSHOT])
            w.queued_bytes = sum(len(x[0]) - x[1] for x in w.out)
            w._send(P.make_pong(99))
            # Pong must land AFTER partial head (index 0) and BEFORE unstarted snapshot.
            self.assertEqual(w.out[0][1], 5)
            self.assertIn(b'"pong"', w.out[1][0])
            self.assertIn(b'"k":2', w.out[2][0])
        finally:
            a.close()
            b.close()

    def test_telemetry_reset_rtt(self):
        t = TEL.NetworkTelemetry()
        n1 = t.begin_ping(10.0)
        self.assertTrue(t.accept_pong(n1, 10.500))
        self.assertAlmostEqual(t.stats(10.5)["rtt_ms"], 500.0, places=1)
        t.reset_rtt()
        self.assertIsNone(t.stats(10.6)["rtt_ms"])
        self.assertTrue(t.ping_due(10.6))

    def test_match_screen_udp_candidate_punch_and_udp_ping(self):
        pygame.init()
        host = MatchScreen()
        client = MatchScreen()
        try:
            host.net_mode = "lan"
            host._start_hosting(0)
            bound_port = host.srv.getsockname()[1]
            client.request_join("127.0.0.1:%d@%s" % (bound_port, host.join_token))
            keys = pygame.key.get_pressed()
            mouse = (0, 0, False)
            # Pump host & client until UDP punches through and UDP pong lands.
            deadline = time.monotonic() + 2.5
            while time.monotonic() < deadline:
                host.update(keys, mouse, 1.0 / 60.0)
                client.update(keys, mouse, 1.0 / 60.0)
                if (client._udp_active
                        and host.peers and host.peers[0].udp_ready
                        and client._udp_last_pong_at > 0.0):
                    break
                time.sleep(0.01)
            self.assertTrue(host.peers and host.peers[0].udp_ready)
            self.assertTrue(client._udp_active)
            self.assertGreater(client._udp_last_pong_at, 0.0)
            stats = client.net_telemetry.stats()
            self.assertIsNotNone(stats["rtt_ms"])
            self.assertLess(stats["rtt_ms"], 100.0)
        finally:
            client.close()
            host.close()

    def test_portmap_upnp_root_device_and_natpmp_rfc6886(self):
        from unittest.mock import patch
        from net import portmap as PM
        from net import tcp_tunnel as TT

        xml = (
            b'<?xml version="1.0"?>'
            b'<root xmlns="urn:schemas-upnp-org:device-1-0">'
            b'<device><deviceType>urn:schemas-upnp-org:device:InternetGatewayDevice:1</deviceType>'
            b'<deviceList><device><deviceType>urn:schemas-upnp-org:device:WANDevice:1</deviceType>'
            b'<deviceList><device><deviceType>urn:schemas-upnp-org:device:WANConnectionDevice:1</deviceType>'
            b'<serviceList><service>'
            b'<serviceType>urn:schemas-upnp-org:service:WANIPConnection:1</serviceType>'
            b'<controlURL>/ctl/IPConn</controlURL>'
            b'</service></serviceList></device></deviceList></device></deviceList>'
            b'</device></root>'
        )
        self.assertEqual(
            PM._find_wan_service(xml),
            ("/ctl/IPConn", "urn:schemas-upnp-org:service:WANIPConnection:1"),
        )

        # RFC 6886: EXTERNAL request is 2 bytes, MAP request is 12 bytes;
        # try_natpmp still maps when EXTERNAL returns code 3 (PPPoE/MiniUPnPd).
        sent = []
        replies = [
            struct.pack("!BBHI", 0, 0x80, 3, 42) + b"\x00\x00\x00\x00",
            struct.pack("!BBHIHHI", 0, 0x82, 0, 43, 27017, 27017, 3600),
        ]

        class _FakeSock:
            def sendto(self, data, addr):
                sent.append((data, addr))
            def settimeout(self, _t):
                pass
            def recvfrom(self, _n):
                return replies.pop(0), ("192.168.0.1", 5351)
            def close(self):
                pass

        with patch.object(PM, "_default_gateway", return_value="192.168.0.1"), \
                patch.object(PM.socket, "socket", return_value=_FakeSock()):
            res = PM.try_natpmp(27017, lifetime=3600, protocol="TCP")
        self.assertTrue(res.ok)
        self.assertEqual(res.method, "natpmp")
        self.assertIsNone(res.external_ip)
        self.assertEqual(len(sent[0][0]), 2)
        self.assertEqual(len(sent[1][0]), 12)
        self.assertEqual(struct.unpack("!BBHHHI", sent[1][0]),
                         (0, PM.OPCODE_MAP, 0, 27017, 27017, 3600))

        # Combined bore failure + ngrok 8013 must report bore unreachable, not
        # tell the user to "use bundled bore instead".
        combined = TT.explain_error(
            "bore could not open a TCP tunnel: timed out; "
            "ngrok did not provide a TCP address: ERR_NGROK_8013"
        )
        self.assertIn("bore.pub", combined)
        self.assertNotIn("use bundled bore instead", combined)
        only_ngrok = TT.explain_error("ERROR: ERR_NGROK_8013")
        self.assertIn("8013", only_ngrok)
        self.assertIn("bore", only_ngrok)


if __name__ == "__main__":
    unittest.main()
