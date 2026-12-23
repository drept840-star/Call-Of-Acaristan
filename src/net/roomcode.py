"""Short, game-branded room codes for direct arena matches.

A room code is the host's address in disguise. It packs the IPv4 and port
into a compact Crockford-base32 string with an in-universe prefix, so a host
can hand a friend a handful of characters instead of an IP (which is easy
to mistype) - and the friend can read it out loud over voice chat.

    >>> decode(encode("82.78.75.76", 27015))
    ('82.78.75.76', 27015)

No server is involved: the code *is* the address. That is deliberate. A
board that maps codes to addresses would be a rendezvous service - more
infrastructure, and a separate project. This works the moment the host can
accept an inbound connection at all (UPnP/NAT-PMP forwarding; see
net/portmap.py), which is the same requirement as sharing a raw address.

The prefix is pure flavour: it says which corner of Acaristan the match
belongs to (the coalition, the party, Route 12, ...). encode() mints one at
random so every host is not handed the same "ACAR-..." string, and decode()
accepts the whole pool so a code from an older build still opens. The last
symbol is a checksum, so a mistyped code is rejected instead of happily
connecting to some random address.
"""

import random
import re
import socket

# In-universe prefixes. All of them fit the fiction, all of them are four
# characters or fewer (so the code stays short enough to read aloud), and
# none of them use "-". Adding one here is all it takes to make a new flavour
# decode; LEGACY_PREFIXES below is for flavours a friend may still be holding.
PREFIX_POOL = (
    "ACAR",   # Acaristan - the national registry everything is filed under
    "KRAP",   # the KRAP peacekeeping coalition
    "KRPN",   # KRAPNET, the relay the server browser talks to
    "IPA",    # Independent Party Acaristan - the ruling party
    "MAG",    # Maru's Anarchy Group
    "R12",    # the Route 12 corridor
    "MARU",   # Maru's underground cell
    "BIRI",   # Biribel's field callsign
    "VOLK",   # Volkov logistics
)

# Codes minted by an older build still decode. Kept separate from the pool so
# retiring a flavour can never orphan a code somebody already wrote down.
LEGACY_PREFIXES = ()

PREFIXES = PREFIX_POOL + LEGACY_PREFIXES
DEFAULT_PREFIX = "ACAR"

# Match the longest prefix first: "ACARIS" and "ACAR" must not be resolved by
# whichever happens to come first in the tuple.
_PREFIXES_LONGEST_FIRST = tuple(sorted(PREFIXES, key=len, reverse=True))

# Crockford base32: no I, L, O or U, so handwriting (and reading aloud)
# cannot be defeated by the I/1 and O/0 confusion.
_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_CHECK_MOD = len(_ALPHABET)
_DECODE = {ch: i for i, ch in enumerate(_ALPHABET)}
# Fold the letters people still type onto the digits they resemble.
_DECODE.update({"I": 1, "L": 1, "O": 0, "U": 0})

# 4 (IPv4) + 2 (port) bytes = 48 bits -> exactly 10 base32 symbols,
# plus one checksum symbol.
_BODY_SYMBOLS = 10


def random_prefix(rng=None):
    """Pick one in-universe prefix. ``rng`` takes a seeded random.Random."""
    return (random if rng is None else rng).choice(PREFIX_POOL)


def _payload_values(host, port):
    raw = socket.inet_aton(str(host)) + int(port).to_bytes(2, "big")
    bits = "".join(format(b, "08b") for b in raw)     # 48 bits
    bits += "0" * ((-len(bits)) % 5)                  # pad to 50 = 10x5
    return [int(bits[i:i + 5], 2) for i in range(0, len(bits), 5)]


def encode(host, port, prefix=None):
    """(host, port) -> "KRAP-XXXXX-XXXXXX", or "" if not a usable IPv4/port.

    ``prefix`` defaults to a random in-universe flavour; pass one explicitly
    (e.g. a host that wants to keep a single flavour for a whole session).
    """
    try:
        vals = _payload_values(host, port)
    except (OSError, OverflowError, ValueError, TypeError):
        return ""
    if prefix is None:
        prefix = random_prefix()
    vals.append(sum(vals) % _CHECK_MOD)               # checksum symbol
    body = "".join(_ALPHABET[v] for v in vals)
    return "%s-%s-%s" % (str(prefix).upper(), body[:_BODY_SYMBOLS // 2],
                         body[_BODY_SYMBOLS // 2:])


def decode(code):
    """Room code -> (host, port), or None if it is not a valid code.

    Accepts any prefix in PREFIX_POOL (or LEGACY_PREFIXES) and is tolerant of
    case, spaces and dashes. Anything containing address punctuation (dots or
    colons) is rejected, so a plain "1.2.3.4:27015" is never mistaken for a
    code - callers can try this first and fall back to parsing a raw address.
    """
    if not isinstance(code, str):
        return None
    text = code.strip().upper().replace(" ", "")
    if not text or "." in text or ":" in text:
        return None
    for p in _PREFIXES_LONGEST_FIRST:
        if text.startswith(p + "-"):
            text = text[len(p) + 1:]
            break
    text = text.replace("-", "")
    if len(text) != _BODY_SYMBOLS + 1:
        return None
    vals = []
    for ch in text:
        v = _DECODE.get(ch)
        if v is None:
            return None
        vals.append(v)
    body, check = vals[:_BODY_SYMBOLS], vals[_BODY_SYMBOLS]
    if sum(body) % _CHECK_MOD != check:
        return None
    bits = "".join(format(v, "05b") for v in body)
    data = bytes(int(bits[i:i + 8], 2) for i in range(0, 48, 8))
    host = ".".join(str(b) for b in data[:4])
    port = int.from_bytes(data[4:6], "big")
    if not (1 <= port <= 65535):
        return None
    return host, port


# ── Compact serverless invites (address + full 32-bit join token) ──────────
# Legacy encode()/decode() always produce 11 Crockford symbols (no token).
# Compact codes pack the 8-hex-char (32-bit) join token right into the same
# Crockford base32 string with a 2-bit mode tag and trailing checksum symbol,
# cutting typical internet invites dramatically with zero server needed:
#   - 12 symbols (XXXXXX-XXXXXX, 13 chars):              bore.pub:PORT + 32b token
#   - 15 symbols (XXXXX-XXXXX-XXXXX, 17 chars):          IPv4:27017    + 32b token
#   - 18 symbols (XXXXXX-XXXXXX-XXXXXX, 20 chars):       IPv4:PORT     + 32b token
#   - 24 symbols (XXXXXX-XXXXXX-XXXXXX-XXXXXX, 27 ch):   *.run.pinggy-free.link:PORT + 32b token
# All lengths (12 / 15 / 18 / 24) are strictly disjoint from legacy (11) and
# from UDP relay short codes (4), so decoding is completely unambiguous.
DEFAULT_MATCH_PORT = 27017
BORE_HOST = "bore.pub"
PINGGY_SUFFIX = ".run.pinggy-free.link"
_PINGGY_RE = re.compile(
    r"^([a-z]{1,6})-(\d{1,3})-(\d{1,3})-(\d{1,3})-(\d{1,3})\.run\.pinggy-free\.link$"
)
_MODE_PINGGY = 0        # 00: 29b tag (1..6 a-z) + 32b IPv4 + 16b port + 32b token -> 23+1 = 24
_MODE_BORE = 1          # 01: bore.pub + 16b port + 32b token -> 11 data + 1 check = 12
_MODE_IPV4_DEF = 2      # 10: 32b IPv4 + 32b token (port 27017) -> 14 data + 1 check = 15
_MODE_IPV4_PORT = 3     # 11: 32b IPv4 + 16b port + 32b token -> 17 data + 1 check = 18
_COMPACT_SPECS = {
    12: (_MODE_BORE, 50),
    15: (_MODE_IPV4_DEF, 66),
    18: (_MODE_IPV4_PORT, 82),
    24: (_MODE_PINGGY, 111),
}


def _encode_pinggy_tag(tag):
    """Encode 1..6 lowercase ASCII letters in base-27 (0 = empty/pad, 1..26 = a..z)."""
    val = 0
    for ch in tag:
        val = val * 27 + (ord(ch) - ord("a") + 1)
    return val


def _decode_pinggy_tag(val):
    """Inverse of ``_encode_pinggy_tag`` -> 1..6 lowercase letters or ``""``."""
    if not (1 <= val < 27 ** 6):
        return ""
    chars = []
    cur = val
    while cur > 0:
        digit = cur % 27
        if digit == 0:
            return ""
        chars.append(chr(ord("a") + digit - 1))
        cur //= 27
    if not (1 <= len(chars) <= 6):
        return ""
    return "".join(reversed(chars))


def _pack_compact(bits, data_syms):
    pad = data_syms * 5 - len(bits)
    if pad < 0:
        return ""
    bits += "0" * pad
    vals = [int(bits[i:i + 5], 2) for i in range(0, len(bits), 5)]
    vals.append(sum(vals) % _CHECK_MOD)
    return "".join(_ALPHABET[v] for v in vals)


def _group_compact(raw):
    n = len(raw)
    if n == 12:
        return "%s-%s" % (raw[:6], raw[6:])
    if n == 15:
        return "%s-%s-%s" % (raw[:5], raw[5:10], raw[10:])
    if n == 18:
        return "%s-%s-%s" % (raw[:6], raw[6:12], raw[12:])
    if n == 24:
        return "%s-%s-%s-%s" % (raw[:6], raw[6:12], raw[12:18], raw[18:])
    return raw


def encode_compact(host, port, token):
    """Pack ``(host, port, 8-hex-token)`` into a shorter Crockford string.

    Supports ``bore.pub``, IPv4 (default port 27017 or custom), and standard
    Pinggy free hostnames (``<letters>-<a>-<b>-<c>-<d>.run.pinggy-free.link``).
    Returns ``""`` for unsupported hostnames/tokens so callers fall back to
    ``host:port@TOKEN``.
    """
    try:
        port_i = int(port)
    except (TypeError, ValueError):
        return ""
    if not (1 <= port_i <= 65535):
        return ""
    tok = str(token or "").strip().upper()
    if len(tok) != 8:
        return ""
    try:
        tok_int = int(tok, 16)
    except ValueError:
        return ""
    if not (0 <= tok_int <= 0xFFFFFFFF):
        return ""

    host_s = str(host or "").strip().lower()
    if host_s == BORE_HOST:
        bits = format(_MODE_BORE, "02b") + format(port_i, "016b") + format(tok_int, "032b")
        raw = _pack_compact(bits, 11)
    else:
        pm = _PINGGY_RE.match(host_s)
        if pm is not None:
            octets = [int(pm.group(i)) for i in range(2, 6)]
            if all(0 <= o <= 255 for o in octets):
                ip_int = int.from_bytes(bytes(octets), "big")
                tag_int = _encode_pinggy_tag(pm.group(1))
                bits = (format(_MODE_PINGGY, "02b") + format(tag_int, "029b")
                        + format(ip_int, "032b") + format(port_i, "016b")
                        + format(tok_int, "032b"))
                raw = _pack_compact(bits, 23)
                return _group_compact(raw) if raw else ""
            return ""
        try:
            ip_bytes = socket.inet_aton(host_s)
        except OSError:
            return ""
        ip_int = int.from_bytes(ip_bytes, "big")
        if port_i == DEFAULT_MATCH_PORT:
            bits = format(_MODE_IPV4_DEF, "02b") + format(ip_int, "032b") + format(tok_int, "032b")
            raw = _pack_compact(bits, 14)
        else:
            bits = (format(_MODE_IPV4_PORT, "02b") + format(ip_int, "032b")
                    + format(port_i, "016b") + format(tok_int, "032b"))
            raw = _pack_compact(bits, 17)
    return _group_compact(raw) if raw else ""


def decode_compact(code):
    """Compact room code -> ``(host, port, token_hex8)`` or ``None``."""
    if not isinstance(code, str):
        return None
    text = code.strip().upper().replace(" ", "").replace("-", "")
    if not text or "." in text or ":" in text or "@" in text:
        return None
    spec = _COMPACT_SPECS.get(len(text))
    if spec is None:
        return None
    want_mode, payload_bits = spec
    vals = []
    for ch in text:
        v = _DECODE.get(ch)
        if v is None:
            return None
        vals.append(v)
    body, check = vals[:-1], vals[-1]
    if sum(body) % _CHECK_MOD != check:
        return None
    bits = "".join(format(v, "05b") for v in body)
    # All trailing pad bits must be zero (rejects single-bit corruption).
    if any(b != "0" for b in bits[payload_bits:]):
        return None
    mode = int(bits[:2], 2)
    if mode != want_mode:
        return None
    if mode == _MODE_PINGGY:
        tag_int = int(bits[2:31], 2)
        tag = _decode_pinggy_tag(tag_int)
        if not tag:
            return None
        ip_int = int(bits[31:63], 2)
        octets = ip_int.to_bytes(4, "big")
        port = int(bits[63:79], 2)
        tok = int(bits[79:111], 2)
        host = "%s-%d-%d-%d-%d%s" % (
            tag, octets[0], octets[1], octets[2], octets[3], PINGGY_SUFFIX)
    elif mode == _MODE_BORE:
        port = int(bits[2:18], 2)
        tok = int(bits[18:50], 2)
        host = BORE_HOST
    elif mode == _MODE_IPV4_DEF:
        ip_int = int(bits[2:34], 2)
        port = DEFAULT_MATCH_PORT
        tok = int(bits[34:66], 2)
        host = socket.inet_ntoa(ip_int.to_bytes(4, "big"))
    elif mode == _MODE_IPV4_PORT:
        ip_int = int(bits[2:34], 2)
        port = int(bits[34:50], 2)
        tok = int(bits[50:82], 2)
        host = socket.inet_ntoa(ip_int.to_bytes(4, "big"))
    else:
        return None
    if not (1 <= port <= 65535):
        return None
    return host, port, "%08X" % tok
