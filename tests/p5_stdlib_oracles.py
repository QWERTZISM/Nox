#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Independent oracles for tests/p5_stdlib.py (split for 1200-line cap)."""
import base64, bz2, datetime, gzip, hashlib, hmac as hmac_mod, json, lzma, struct, tomllib, zlib
import xml.etree.ElementTree as ET
# ---------- independent oracles ----------
MASK64 = (1 << 64) - 1


def rotl64(x, r):
    return ((x << r) | (x >> (64 - r))) & MASK64


def xxh64(data, seed=0):
    p1, p2, p3, p4, p5 = (11400714785074694791,
                          14029467366897019727,
                          1609587929392839161,
                          9650029242287828579,
                          2870177450012600261)
    n = len(data)
    i = 0

    def rnd(acc, lane):
        return (rotl64((acc + lane * p2) & MASK64, 31)
                * p1) & MASK64

    if n >= 32:
        v = [(seed + p1 + p2) & MASK64, (seed + p2) & MASK64,
             seed & MASK64, (seed - p1) & MASK64]
        while i + 32 <= n:
            for lane in range(4):
                v[lane] = rnd(v[lane], struct.unpack_from(
                    "<Q", data, i + lane * 8)[0])
            i += 32
        h = (rotl64(v[0], 1) + rotl64(v[1], 7)
             + rotl64(v[2], 12) + rotl64(v[3], 18)) & MASK64
        for lane in range(4):
            h ^= rnd(0, v[lane])
            h = (h * p1 + p4) & MASK64
    else:
        h = (seed + p5) & MASK64
    h = (h + n) & MASK64
    while i + 8 <= n:
        h ^= rnd(0, struct.unpack_from("<Q", data, i)[0])
        h = (rotl64(h, 27) * p1 + p4) & MASK64
        i += 8
    if i + 4 <= n:
        h ^= (struct.unpack_from("<I", data, i)[0] * p1) \
            & MASK64
        h = (rotl64(h, 23) * p2 + p3) & MASK64
        i += 4
    while i < n:
        h ^= (data[i] * p5) & MASK64
        h = (rotl64(h, 11) * p1) & MASK64
        i += 1
    h ^= h >> 33
    h = (h * p2) & MASK64
    h ^= h >> 29
    h = (h * p3) & MASK64
    h ^= h >> 32
    return h


def xxh32(data, seed=0):
    m = 0xFFFFFFFF
    p1, p2, p3, p4, p5 = (2654435761, 2246822519, 3266489917,
                          668265263, 374761393)
    n = len(data)
    i = 0

    def rotl(x, r):
        return ((x << r) | (x >> (32 - r))) & m

    def rnd(acc, lane):
        return (rotl((acc + lane * p2) & m, 13) * p1) & m

    if n >= 16:
        v = [(seed + p1 + p2) & m, (seed + p2) & m, seed & m,
             (seed - p1) & m]
        while i + 16 <= n:
            for lane in range(4):
                v[lane] = rnd(v[lane], struct.unpack_from(
                    "<I", data, i + lane * 4)[0])
            i += 16
        h = (rotl(v[0], 1) + rotl(v[1], 7) + rotl(v[2], 12)
             + rotl(v[3], 18)) & m
    else:
        h = (seed + p5) & m
    h = (h + n) & m
    while i + 4 <= n:
        h = (h + struct.unpack_from("<I", data, i)[0] * p3) & m
        h = (rotl(h, 17) * p4) & m
        i += 4
    while i < n:
        h = (h + data[i] * p5) & m
        h = (rotl(h, 11) * p1) & m
        i += 1
    h ^= h >> 15
    h = (h * p2) & m
    h ^= h >> 13
    h = (h * p3) & m
    h ^= h >> 16
    return h


def cbor_head(major, arg):
    if arg < 24:
        return bytes([major << 5 | arg])
    if arg < 256:
        return bytes([major << 5 | 24, arg])
    if arg < 65536:
        return bytes([major << 5 | 25]) \
            + struct.pack(">H", arg)
    if arg < 2 ** 32:
        return bytes([major << 5 | 26]) \
            + struct.pack(">I", arg)
    return bytes([major << 5 | 27]) + struct.pack(">Q", arg)


def cbor_encode_py(v):
    if v is None:
        return b"\xf6"
    if v is True:
        return b"\xf5"
    if v is False:
        return b"\xf4"
    if isinstance(v, int):
        return cbor_head(0, v) if v >= 0 \
            else cbor_head(1, -1 - v)
    if isinstance(v, float):
        # Match the Nox shortest-float rule for the values
        # used here (f16/f32 exact or f64).
        try:
            f16 = struct.pack(">e", v)
            if struct.unpack(">e", f16)[0] == v:
                return b"\xf9" + f16
        except (OverflowError, struct.error):
            pass
        f32 = struct.pack(">f", v)
        if struct.unpack(">f", f32)[0] == v:
            return b"\xfa" + f32
        return b"\xfb" + struct.pack(">d", v)
    if isinstance(v, bytes):
        return cbor_head(2, len(v)) + v
    if isinstance(v, str):
        raw = v.encode()
        return cbor_head(3, len(raw)) + raw
    if isinstance(v, list):
        return cbor_head(4, len(v)) + b"".join(
            cbor_encode_py(x) for x in v)
    if isinstance(v, dict):
        out = cbor_head(5, len(v))
        for k, val in v.items():
            out += cbor_encode_py(k) + cbor_encode_py(val)
        return out
    raise TypeError(v)


# HPKE oracle (RFC 9180 base, X25519/HKDF-SHA256/ChaChaPoly)
def x25519_py(scalar_bytes, u_bytes):
    p = 2 ** 255 - 19
    k = bytearray(scalar_bytes)
    k[0] &= 248
    k[31] &= 127
    k[31] |= 64
    n = int.from_bytes(k, "little")
    x1 = int.from_bytes(u_bytes, "little") & ((1 << 255) - 1)
    x2, z2, x3, z3, swap = 1, 0, x1, 1, 0
    a24 = 121665
    for t in range(254, -1, -1):
        bit = (n >> t) & 1
        swap ^= bit
        if swap:
            x2, x3 = x3, x2
            z2, z3 = z3, z2
        swap = bit
        a = (x2 + z2) % p
        aa = a * a % p
        b = (x2 - z2) % p
        bb = b * b % p
        e = (aa - bb) % p
        c = (x3 + z3) % p
        d = (x3 - z3) % p
        da = d * a % p
        cb = c * b % p
        x3 = (da + cb) ** 2 % p
        z3 = x1 * (da - cb) ** 2 % p
        x2 = aa * bb % p
        z2 = e * (aa + a24 * e) % p
    if swap:
        x2, x3 = x3, x2
        z2, z3 = z3, z2
    return (x2 * pow(z2, p - 2, p) % p).to_bytes(32, "little")


def hkdf_extract(salt, ikm):
    if not salt:
        salt = b"\x00" * 32
    return hmac_mod.new(salt, ikm, hashlib.sha256).digest()


def hkdf_expand(prk, info, length):
    out, prev, counter = b"", b"", 1
    while len(out) < length:
        prev = hmac_mod.new(prk, prev + info
                            + bytes([counter]),
                            hashlib.sha256).digest()
        out += prev
        counter += 1
    return out[:length]


def chacha_block(key, nonce, counter):
    consts = [0x61707865, 0x3320646e, 0x79622d32, 0x6b206574]
    state = consts + list(struct.unpack("<8I", key)) \
        + [counter] + list(struct.unpack("<3I", nonce))
    work = state[:]

    def qr(a, b, c, d):
        m = 0xFFFFFFFF
        work[a] = (work[a] + work[b]) & m
        work[d] ^= work[a]
        work[d] = ((work[d] << 16) | (work[d] >> 16)) & m
        work[c] = (work[c] + work[d]) & m
        work[b] ^= work[c]
        work[b] = ((work[b] << 12) | (work[b] >> 20)) & m
        work[a] = (work[a] + work[b]) & m
        work[d] ^= work[a]
        work[d] = ((work[d] << 8) | (work[d] >> 24)) & m
        work[c] = (work[c] + work[d]) & m
        work[b] ^= work[c]
        work[b] = ((work[b] << 7) | (work[b] >> 25)) & m

    for _ in range(10):
        qr(0, 4, 8, 12); qr(1, 5, 9, 13)
        qr(2, 6, 10, 14); qr(3, 7, 11, 15)
        qr(0, 5, 10, 15); qr(1, 6, 11, 12)
        qr(2, 7, 8, 13); qr(3, 4, 9, 14)
    return struct.pack("<16I", *[(a + b) & 0xFFFFFFFF
                                 for a, b in zip(work, state)])


def poly1305_mac(key, msg):
    r = int.from_bytes(key[:16], "little") \
        & 0x0ffffffc0ffffffc0ffffffc0fffffff
    s = int.from_bytes(key[16:], "little")
    p = (1 << 130) - 5
    acc = 0
    for i in range(0, len(msg), 16):
        chunk = msg[i:i + 16]
        acc += int.from_bytes(chunk, "little") \
            + (1 << (8 * len(chunk)))
        acc = (r * acc) % p
    return ((acc + s) % (1 << 128)).to_bytes(16, "little")


def chacha_poly_encrypt(key, nonce, plaintext, aad):
    poly_key = chacha_block(key, nonce, 0)[:32]
    stream = b""
    counter = 1
    while len(stream) < len(plaintext):
        stream += chacha_block(key, nonce, counter)
        counter += 1
    ct = bytes(a ^ b for a, b in zip(plaintext, stream))

    def pad16(x):
        return b"" if len(x) % 16 == 0 \
            else b"\x00" * (16 - len(x) % 16)

    mac_data = aad + pad16(aad) + ct + pad16(ct) \
        + struct.pack("<Q", len(aad)) \
        + struct.pack("<Q", len(ct))
    return ct + poly1305_mac(poly_key, mac_data)


def hpke_seal_py(pk_r, sk_e, info, aad, plaintext):
    suite = b"HPKE" + struct.pack(">HHH", 0x20, 1, 3)
    kem_suite = b"KEM" + struct.pack(">H", 0x20)
    enc = x25519_py(sk_e, (9).to_bytes(32, "little"))
    dh = x25519_py(sk_e, pk_r)

    def labeled_extract(salt, label, ikm, suite_id):
        return hkdf_extract(salt, b"HPKE-v1" + suite_id
                            + label + ikm)

    def labeled_expand(prk, label, info_, length, suite_id):
        return hkdf_expand(prk, struct.pack(">H", length)
                           + b"HPKE-v1" + suite_id + label
                           + info_, length)

    eae = labeled_extract(b"", b"eae_prk", dh, kem_suite)
    shared = labeled_expand(eae, b"shared_secret",
                            enc + pk_r, 32, kem_suite)
    psk_id_hash = labeled_extract(b"", b"psk_id_hash", b"",
                                  suite)
    info_hash = labeled_extract(b"", b"info_hash", info, suite)
    context = b"\x00" + psk_id_hash + info_hash
    secret = labeled_extract(shared, b"secret", b"", suite)
    key = labeled_expand(secret, b"key", context, 32, suite)
    nonce = labeled_expand(secret, b"base_nonce", context,
                           12, suite)
    return enc, chacha_poly_encrypt(key, nonce, plaintext, aad)


def toml_expected(doc):
    value = tomllib.loads(doc)

    def convert(v):
        if isinstance(v, datetime.datetime):
            return v.isoformat().replace("+00:00", "Z") \
                if v.tzinfo else v.isoformat()
        if isinstance(v, (datetime.date, datetime.time)):
            text = v.isoformat()
            if "." in text:
                text = text.rstrip("0").rstrip(".")
            return text
        if isinstance(v, float):
            if v != v:
                return "nan"
            if v == float("inf"):
                return "inf"
            if v == float("-inf"):
                return "-inf"
            return v
        if isinstance(v, dict):
            return {k: convert(x) for k, x in v.items()}
        if isinstance(v, list):
            return [convert(x) for x in v]
        return v

    return json.dumps(convert(value), ensure_ascii=True)


TOML_VALID = [
    'title = "x"\n[owner]\nname = "Tom"\nage = 42\n',
    "a = [1, 2.5, \"three\", true]\n"
    "b = {x = 1, y = {z = 2}}\nc = 0xdead_BEEF\n"
    "d = 1979-05-27T07:32:00Z\ne = 3.1415\nf = inf\n"
    "g = 'literal\\n'\n",
    "[[products]]\nname = \"a\"\n[[products]]\n"
    "name = \"b\"\n[products.details]\nw = 1\n"
    "[[products]]\nname = \"c\"\n",
    "[fruit]\napple.color = \"red\"\n"
    "apple.taste.sweet = true\n\"quoted key\" = 1\n"
    "'literal key' = 2\n",
    's = """\nhello\nworld"""\nt = \'\'\'raw\\text\'\'\'\n'
    'u = "tab\\tnl\\n uni\\u00e9"\n',
    "a = [[1, 2], [3]]\nb = -17\nc = 1_000_000\n"
    "d = 0o755\ne = 0b1010\nf = 6.626e-34\n"
    "g = 2024-01-15\nh = 07:32:00.5\ni = -inf\nj = nan\n"
    "k = +99\nl = 5e22\n",
    "# only a comment\n",
    "[a.b.c]\nx = 1\n[a.b]\ny = 2\n[a]\nz = 3\n",
    "arr = [\n  1, # comment\n  2,\n]\n"
    "point = {x = 1, y = 2}\n",
    "[[bin]]\nname = \"a\"\n[bin.meta]\nv = 1\n"
    "[[bin]]\nname = \"b\"\n[bin.meta]\nv = 2\n",
]
TOML_INVALID = [
    "a=1\na=2\n", "[t]\na=1\n[t]\nb=2\n",
    "[fruit]\napple.color='red'\n[fruit.apple]\n",
    "a=01\n", "a='unterminated\n", "a={x=1,\ny=2}\n",
    "a={x=1,x=2}\n", "a={x=1}\na.y=2\n",
    "a=[1,2]\n[a.b]\n", "a=2024-13-01\n", "a=1__2\n",
    "[t]\na.b=1\na=2\n", "a=0x\n", "a=[1,,2]\n",
    "key = \n", "= 1\n", "a = tru\n",
]

CBOR_VALUES = [
    0, 23, 24, 255, 256, 65535, 1000000, 2 ** 32,
    -1, -24, -25, -1000, -2 ** 40,
    True, False, None, 1.5, 1.1, -4.1, 100000.0,
    "", "IETF", "hello world", b"", b"\x01\x02\x03",
    [1, 2, 3], [1, [2, 3], [4, 5]],
    {"a": 1, "b": [2, 3]}, {1: "one", 2: "two"},
    {"nested": {"deep": [True, None, 3.5]}},
]
# RFC 8949 appendix A decode vectors: hex -> diagnostic
CBOR_DECODE = [
    ("00", "0"), ("17", "23"), ("1818", "24"),
    ("20", "-1"), ("3863", "-100"),
    ("6449455446", '"IETF"'), ("83010203", "[1, 2, 3]"),
    ("a201020304", "{1: 2, 3: 4}"),
    ("f4", "false"), ("f5", "true"), ("f6", "null"),
    ("f7", "undefined"), ("f93c00", "1.0"),
    ("f93e00", "1.5"), ("fa47c35000", "100000.0"),
    ("fb3ff199999999999a", "1.1"),
    ("5f42010243030405ff", "h'0102030405'"),
    ("7f657374726561646d696e67ff", '"streaming"'),
    ("9fff", "[]"), ("9f018202039f0405ffff",
     "[1, [2, 3], [4, 5]]"),
    ("bf61610161629f0203ffff", '{"a": 1, "b": [2, 3]}'),
    ("c074323031332d30332d32315432303a30343a30305a",
     '0("2013-03-21T20:04:00Z")'),
    ("d820f4", "32(false)"), ("f0", "simple(16)"),
    ("f820", "simple(32)"),
]

DNS_RESPONSE = bytes.fromhex(
    "123481800001000200010001"
    "076578616d706c6503636f6d0000010001"
    "c00c000100010000003c00045db8d822"
    "c00c001c00010000003c0010"
    "26062800022000000000000000000000"
    "c00c000200010000003c0005" "026e73c00c"
    "c00c000f00010000003c0009" "000a" "046d61696cc00c")
DNS_LOOP = bytes.fromhex(
    "123481800001000000000000c00c00010001")


def nix_hex_literal(data: bytes) -> str:
    return '"' + data.hex() + '"'


