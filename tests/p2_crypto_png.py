#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""P2 tranche: GHASH basis speedup + PNG streaming/row API.

AES-GCM: NIST/McGrew-Viega known-answer vectors plus a random
differential against an independent Python GHASH (SP 800-38D
bit-serial reference) combined with OpenSSL-CLI AES for H, the
CTR keystream and the tag mask, across key sizes, nonce lengths
(incl. non-12-byte, GHASH-derived J0), AAD and plaintext
lengths around block boundaries. Tamper rejection included.

PNG: row API differential against both the whole-image decoder
and a Python RGBA8 oracle, on spec-generated images across
every color type / legal bit depth, PLTE/tRNS, all five
filters, split IDAT, and Adam7 (buffered fallback, labelled
via is_buffered). Negative cases: bad filter byte surfacing at
the failing row (reader stays failed), palette index out of
range, CRC and cap errors at open, Adam7 bad filter at open.
Memory: peak RSS of row vs whole decode of a 1600x1600 RGB
image read from a file. Programs run with --audit-heap.
"""
import os
import random
import resource
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
checks = 0
failures = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")


def build_env():
    env = dict(os.environ)
    llvm = Path.home() / "workspace/llvm-local/root/usr/lib" \
        / "x86_64-linux-gnu"
    if llvm.is_dir():
        env["LD_LIBRARY_PATH"] = str(llvm) + os.pathsep \
            + env.get("LD_LIBRARY_PATH", "")
        env["LIBRARY_PATH"] = str(llvm) + os.pathsep \
            + env.get("LIBRARY_PATH", "")
    return env


def build(tmp, name, src):
    p = ROOT / f".p2_{name}.nx"
    p.write_text(src)
    exe = tmp / name
    if exe.exists():
        exe.unlink()
    try:
        r = subprocess.run(
            [FRONTEND, "build", str(p), "--audit-heap", "-O2",
             "-o", str(exe)],
            capture_output=True, text=True, timeout=600,
            cwd=ROOT, env=build_env())
    finally:
        p.unlink(missing_ok=True)
    check(f"{name} build", r.returncode == 0,
          (r.stdout + r.stderr)[:800])
    return exe if r.returncode == 0 else None


def run_exe(exe, timeout=300):
    q = subprocess.run([str(exe)], capture_output=True,
                       text=True, timeout=timeout, env=build_env())
    check(f"{Path(exe).name} heap-audit",
          q.returncode == 0
          and "0 live blocks, 0 live bytes" in q.stderr,
          f"rc={q.returncode} err={q.stderr[:400]!r} "
          f"out={q.stdout[:400]!r}")
    return q.stdout.strip().splitlines()


HELPER = r'''
function fill_bytes(n:long long,seed:long long):String {
    let s=String(); let x=seed;
    for i in range(0,n) {
        x=(x*1103515245+12345)%2147483648;
        s.append_byte((unsigned char)((x>>16)%256));
    }
    return move s;
}
function unhex(text:string):String {
    let s=String.from(text);
    let out=String();
    let i:long long=0;
    while i+1<s.length() {
        let hi=(long long)s.byte_at(i);
        let lo=(long long)s.byte_at(i+1);
        if hi>=97 {hi=hi-87;} else {hi=hi-48;}
        if lo>=97 {lo=lo-87;} else {lo=lo-48;}
        out.append_byte((unsigned char)(hi*16+lo));
        i=i+2;
    }
    return move out;
}
function show(v:String):void {
    let digits=String.from("0123456789abcdef");
    let out=String();
    for i in range(0,v.length()) {
        let b=(long long)v.byte_at(i);
        out.append_byte(digits.byte_at(b/16));
        out.append_byte(digits.byte_at(b%16));
    }
    print(out.to_string());
}
function show_result(r:Result<String,int>):void {
    if r.is_err() {
        print(0-r.unwrap_err());
    } else {
        show(r.take());
    }
}
'''


# ---------- independent GCM oracle (GHASH from SP 800-38D) ----------

def ghash_mul(x, h):
    """Bit-serial GHASH multiplication on 16-byte blocks."""
    z = 0
    v = int.from_bytes(h, "big")
    xi = int.from_bytes(x, "big")
    for i in range(128):
        if (xi >> (127 - i)) & 1:
            z ^= v
        if v & 1:
            v = (v >> 1) ^ (0xe1 << 120)
        else:
            v >>= 1
    return z.to_bytes(16, "big")


def ghash(h, aad, ct):
    def absorb(y, data):
        for off in range(0, len(data), 16):
            block = data[off:off + 16].ljust(16, b"\0")
            y = ghash_mul(bytes(a ^ b for a, b in zip(y, block)), h)
        return y
    y = absorb(b"\0" * 16, aad)
    y = absorb(y, ct)
    lens = struct.pack(">QQ", len(aad) * 8, len(ct) * 8)
    return ghash_mul(bytes(a ^ b for a, b in zip(y, lens)), h)


def openssl_aes(key, mode, data, iv=None):
    openssl = shutil.which("openssl")
    args = [openssl, "enc", f"-aes-{len(key) * 8}-{mode}",
            "-K", key.hex(), "-nopad"]
    if iv is not None:
        args += ["-iv", iv.hex()]
    r = subprocess.run(args, input=data, capture_output=True)
    assert r.returncode == 0, r.stderr
    return r.stdout


def gcm_oracle(key, nonce, pt, aad):
    h = openssl_aes(key, "ecb", b"\0" * 16)
    if len(nonce) == 12:
        j0 = nonce + b"\0\0\0\x01"
    else:
        j0 = ghash(h, b"", b"")  # placeholder, replaced below
        # J0 = GHASH_H(nonce || pad || 0^64 || [len*8]_64)
        y = b"\0" * 16
        for off in range(0, len(nonce), 16):
            block = nonce[off:off + 16].ljust(16, b"\0")
            y = ghash_mul(bytes(a ^ b for a, b in zip(y, block)), h)
        lens = struct.pack(">QQ", 0, len(nonce) * 8)
        j0 = ghash_mul(bytes(a ^ b for a, b in zip(y, lens)), h)
    ctr0 = j0[:12] + struct.pack(
        ">I", (struct.unpack(">I", j0[12:])[0] + 1) & 0xffffffff)
    # inc32 counter: OpenSSL CTR increments the full 128 bits;
    # equal here because test plaintexts stay far below 2^32
    # blocks and the low word does not wrap in these cases
    # except the crafted nonce case, which is KAT-checked only.
    ct = openssl_aes(key, "ctr", pt, ctr0) if pt else b""
    s = ghash(h, aad, ct)
    mask = openssl_aes(key, "ecb", j0)
    tag = bytes(a ^ b for a, b in zip(s, mask))
    return ct + tag


def aes_cases(rng):
    stmts, expected = [], []
    z16, z12 = "00" * 16, "00" * 12
    # NIST GCM zero key/nonce, empty and 16-byte plaintext.
    stmts.append(f'show_result(aes_gcm_encrypt(unhex("{z16}"),'
                 f'unhex("{z12}"),String(),String()));')
    expected.append("58e2fccefa7e3061367f1d57a4e7455a")
    stmts.append(f'show_result(aes_gcm_encrypt(unhex("{z16}"),'
                 f'unhex("{z12}"),unhex("{z16}"),String()));')
    expected.append("0388dace60b6a392f328c2b971b2fe78"
                    "ab6e47d42cec13bdf53a67b21257bddf")
    # McGrew-Viega cases 3 and 4.
    gcm_key = "feffe9928665731c6d6a8f9467308308"
    gcm_iv = "cafebabefacedbaddecaf888"
    gcm_pt = ("d9313225f88406e5a55909c5aff5269a"
              "86a7a9531534f7da2e4c303d8a318a72"
              "1c3c0c95956809532fcf0e2449a6b525"
              "b16aedf5aa0de657ba637b39")
    stmts.append(f'show_result(aes_gcm_encrypt(unhex("{gcm_key}"),'
                 f'unhex("{gcm_iv}"),unhex("{gcm_pt}"),String()));')
    expected.append("42831ec2217774244b7221b784d0d49c"
                    "e3aa212f2c02a4e035c17e2329aca12e"
                    "21d514b25466931c7d8f6a5aac84aa05"
                    "1ba30b396a0aac973d58e091"
                    "cc15abcc191161501aabab46b8fbac85")
    gcm_aad = "feedfacedeadbeeffeedfacedeadbeefabaddad2"
    stmts.append(f'show_result(aes_gcm_encrypt(unhex("{gcm_key}"),'
                 f'unhex("{gcm_iv}"),unhex("{gcm_pt[:120]}"),'
                 f'unhex("{gcm_aad}")));')
    expected.append("42831ec2217774244b7221b784d0d49c"
                    "e3aa212f2c02a4e035c17e2329aca12e"
                    "21d514b25466931c7d8f6a5aac84aa05"
                    "1ba30b396a0aac973d58e091"
                    "5bc94fbc3221a5db94fae95ae7121a47")
    # Random differential vs the independent oracle.
    diff = 0
    if shutil.which("openssl"):
        for trial in range(40):
            klen = rng.choice([16, 24, 32])
            key = bytes(rng.randrange(256) for _ in range(klen))
            nonce = bytes(rng.randrange(256) for _ in range(
                rng.choice([8, 12, 12, 12, 16, 20, 1, 31])))
            aad = bytes(rng.randrange(256) for _ in range(
                rng.choice([0, 1, 15, 16, 17, 33, 64])))
            pt = bytes(rng.randrange(256) for _ in range(
                rng.choice([0, 1, 15, 16, 17, 31, 32, 47, 64,
                            129, 255])))
            want = gcm_oracle(key, nonce, pt, aad).hex()
            stmts.append(
                f'show_result(aes_gcm_encrypt(unhex("{key.hex()}"),'
                f'unhex("{nonce.hex()}"),unhex("{pt.hex()}"),'
                f'unhex("{aad.hex()}")));')
            expected.append(want)
            # Decrypt the oracle ciphertext back.
            stmts.append(
                f'show_result(aes_gcm_decrypt(unhex("{key.hex()}"),'
                f'unhex("{nonce.hex()}"),unhex("{want}"),'
                f'unhex("{aad.hex()}")));')
            expected.append(pt.hex())
            diff += 1
    # Tamper: flip a ciphertext bit and a tag bit -> err 2.
    base = expected[3]
    for pos in (0, len(base) - 2):
        bad = list(base)
        bad[pos] = "0" if bad[pos] != "0" else "1"
        stmts.append(
            f'show_result(aes_gcm_decrypt(unhex("{gcm_key}"),'
            f'unhex("{gcm_iv}"),unhex("{"".join(bad)}"),'
            f'unhex("{gcm_aad}")));')
        expected.append("-2")
    # Bulk checksum: 1 MiB AES-256-GCM enc+dec.
    stmts.append(r'''
let bkey=fill_bytes(32,7); let bnonce=fill_bytes(12,9);
let baad=fill_bytes(64,3); let bdata=fill_bytes(1048576,11);
let benc_r=aes_gcm_encrypt(bkey.clone(),bnonce.clone(),
    bdata.clone(),baad.clone());
let benc=benc_r.take();
let bdec_r=aes_gcm_decrypt(bkey.clone(),bnonce.clone(),
    benc.clone(),baad.clone());
let bdec=bdec_r.take();
let bsum:long long=0;
for i in range(0,bdec.length()) {
    bsum=bsum+(long long)bdec.byte_at(i);
}
print(bsum);
print((long long)benc.byte_at(benc.length()-1));''')
    x, total = 11, 0
    for _ in range(1048576):
        x = (x * 1103515245 + 12345) % 2147483648
        total += (x >> 16) % 256
    expected.append(str(total))
    # Last tag byte of the bulk case, from the oracle if present.
    if shutil.which("openssl"):
        def fill(n, seed):
            out = bytearray()
            v = seed
            for _ in range(n):
                v = (v * 1103515245 + 12345) % 2147483648
                out.append((v >> 16) % 256)
            return bytes(out)
        bulk = gcm_oracle(fill(32, 7), fill(12, 9),
                          fill(1048576, 11), fill(64, 3))
        expected.append(str(bulk[-1]))
    else:
        expected.append("SKIP")
    return stmts, expected, diff


# ---------- PNG generation from the spec (test oracle) ----------

def chunk(kind, data):
    return (struct.pack(">I", len(data)) + kind + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff))


def paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def filter_row(row, prev, bpp, ftype):
    out = bytearray()
    for i, v in enumerate(row):
        left = row[i - bpp] if i >= bpp else 0
        up = prev[i] if prev else 0
        up_left = prev[i - bpp] if prev and i >= bpp else 0
        pred = [0, left, up, (left + up) // 2,
                paeth(left, up, up_left)][ftype]
        out.append((v - pred) & 0xff)
    return bytes([ftype]) + bytes(out)


ADAM7 = [(0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4),
         (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2)]


def pack_samples(samples, depth):
    if depth == 8:
        return bytes(samples)
    if depth == 16:
        return b"".join(struct.pack(">H", s) for s in samples)
    out = bytearray()
    acc, bits = 0, 0
    for s in samples:
        acc = (acc << depth) | s
        bits += depth
        if bits == 8:
            out.append(acc)
            acc, bits = 0, 0
    if bits:
        out.append(acc << (8 - bits))
    return bytes(out)


def make_png(w, h, color_type, depth, pixels, palette=None,
             trns=None, interlace=0, filters=None,
             split_idat=False, raw_override=None):
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[color_type]
    bpp = max(1, (channels * depth + 7) // 8)
    raw = b""
    passes = ADAM7 if interlace else [(0, 0, 1, 1)]
    fi = 0
    for (x0, y0, xs, ys) in passes:
        pw = len(range(x0, w, xs))
        ph = len(range(y0, h, ys))
        if pw == 0 or ph == 0:
            continue
        prev = None
        for yy in range(ph):
            y = y0 + yy * ys
            samples = []
            for xx in range(pw):
                x = x0 + xx * xs
                samples.extend(pixels[y][x])
            row = pack_samples(samples, depth)
            ftype = filters[fi % len(filters)] if filters else 0
            fi += 1
            raw += filter_row(row, prev, bpp, ftype)
            prev = row
    if raw_override is not None:
        raw = raw_override
    ihdr = struct.pack(">IIBBBBB", w, h, depth, color_type,
                       0, 0, interlace)
    out = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
    if palette is not None:
        out += chunk(b"PLTE", palette)
    if trns is not None:
        out += chunk(b"tRNS", trns)
    comp = zlib.compress(raw)
    if split_idat and len(comp) > 4:
        mid = len(comp) // 2
        out += chunk(b"IDAT", comp[:mid])
        out += chunk(b"IDAT", comp[mid:])
    else:
        out += chunk(b"IDAT", comp)
    out += chunk(b"IEND", b"")
    return out


def to8(sample, depth):
    if depth == 8:
        return sample
    if depth == 16:
        return sample >> 8
    return sample * 255 // ((1 << depth) - 1)


def expected_rgba(w, h, color_type, depth, pixels, palette=None,
                  trns=None):
    out = bytearray()
    for y in range(h):
        for x in range(w):
            px = pixels[y][x]
            if color_type == 0:
                v = to8(px[0], depth)
                a = 0 if trns is not None and \
                    px[0] == struct.unpack(">H", trns)[0] else 255
                out += bytes([v, v, v, a])
            elif color_type == 2:
                a = 255
                if trns is not None:
                    tr, tg, tb = struct.unpack(">HHH", trns)
                    if px == (tr, tg, tb):
                        a = 0
                out += bytes([to8(px[0], depth), to8(px[1], depth),
                              to8(px[2], depth), a])
            elif color_type == 3:
                idx = px[0]
                r, g, b = palette[idx * 3:idx * 3 + 3]
                a = trns[idx] if trns and idx < len(trns) else 255
                out += bytes([r, g, b, a])
            elif color_type == 4:
                v = to8(px[0], depth)
                out += bytes([v, v, v, to8(px[1], depth)])
            else:
                out += bytes([to8(px[0], depth), to8(px[1], depth),
                              to8(px[2], depth), to8(px[3], depth)])
    return bytes(out)


ROW_HELPER = r'''
function dump_rows(png:String):void {
    let open_r=png_open_rows(png.clone());
    if open_r.is_err() {
        print(0-open_r.unwrap_err());
        return;
    }
    let reader=open_r.take();
    print(reader.width);
    print(reader.height);
    print(reader.color_type);
    print(reader.bit_depth);
    print(reader.interlaced);
    print(reader.is_buffered());
    while true {
        let row_r=reader.next_row();
        if row_r.is_err() {
            print(0-row_r.unwrap_err());
            break;
        }
        let row=row_r.take();
        if row.is_none() {
            let end_mark=String.from("END");
            print(end_mark.to_string());
            break;
        }
        let bytes=row.take();
        show(move bytes);
    }
    print(reader.rows_remaining());
    let whole_r=png_decode(png.clone());
    if whole_r.is_err() {
        print(0-whole_r.unwrap_err());
    } else {
        let img=whole_r.take();
        show(img.pixels.clone());
    }
}
'''


def png_cases(rng):
    stmts, expected = [], []

    def add(png, w, h, ct, depth, rgba, interlace):
        stmts.append(f'dump_rows(unhex("{png.hex()}"));')
        expected.extend([str(w), str(h), str(ct), str(depth),
                         "true" if interlace else "false",
                         "true" if interlace else "false"])
        for y in range(h):
            expected.append(rgba[y * w * 4:(y + 1) * w * 4].hex())
        expected.append("END")
        expected.append("0")
        expected.append(rgba.hex())

    def rand_pixels(w, h, channels, depth):
        top = (1 << depth) - 1
        return [[tuple(rng.randrange(top + 1)
                        for _ in range(channels))
                 for _ in range(w)] for _ in range(h)]

    combos = [(0, 1), (0, 2), (0, 4), (0, 8), (0, 16),
              (2, 8), (2, 16), (3, 1), (3, 2), (3, 4), (3, 8),
              (4, 8), (4, 16), (6, 8), (6, 16)]
    for ci, (ct, depth) in enumerate(combos):
        channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[ct]
        for interlace in (0, 1):
            w, h = 13, 11
            pixels = rand_pixels(w, h, channels, depth)
            palette = trns = None
            if ct == 3:
                entries = 1 << depth
                palette = bytes(rng.randrange(256)
                                for _ in range(entries * 3))
                trns = bytes(rng.randrange(256)
                             for _ in range(entries // 2))
            if ct == 0 and depth >= 8:
                trns = struct.pack(">H", pixels[0][0][0])
            if ct == 2 and depth == 8:
                trns = struct.pack(">HHH", *pixels[1][2])
            filters = [ci % 5, (ci + 1) % 5, 4, 3, 2, 1, 0]
            png = make_png(w, h, ct, depth, pixels, palette,
                           trns, interlace=interlace,
                           filters=filters,
                           split_idat=(ci % 2 == 0))
            rgba = expected_rgba(w, h, ct, depth, pixels,
                                 palette, trns)
            add(png, w, h, ct, depth, rgba, interlace)
    # Tiny images incl. 1x1 and Adam7 passes that are empty.
    for (w, h, interlace) in [(1, 1, 0), (1, 1, 1), (3, 2, 1),
                              (8, 8, 1), (9, 1, 1), (1, 9, 1)]:
        pixels = rand_pixels(w, h, 4, 8)
        png = make_png(w, h, 6, 8, pixels, interlace=interlace,
                       filters=[4, 1, 2, 3, 0])
        add(png, w, h, 6, 8, expected_rgba(w, h, 6, 8, pixels),
            interlace)
    return stmts, expected


def png_negative_cases(rng):
    """Each entry: Nox statements + expected output lines."""
    cases = []
    # Bad filter byte on row 2 of 3 (non-interlaced): row 0,1
    # stream fine, then err 1 and the reader stays failed.
    w, h = 4, 3
    pixels = [[(x * 10 + y, 0, 0) for x in range(w)]
              for y in range(h)]
    good_raw = b"".join(
        b"\x00" + bytes(v for px in row for v in px)
        for row in pixels)
    bad_raw = good_raw[:2 * (1 + w * 3)] + b"\x05" \
        + good_raw[2 * (1 + w * 3) + 1:]
    png = make_png(w, h, 2, 8, pixels, raw_override=bad_raw)
    rgba = expected_rgba(w, h, 2, 8, pixels)
    cases.append((f'''
let o1=png_open_rows(unhex("{png.hex()}"));
let rd1=o1.take();
print(rd1.is_buffered());
let q1=rd1.next_row(); let s1=q1.take(); show(s1.take());
let q2=rd1.next_row(); let s2=q2.take(); show(s2.take());
let q3=rd1.next_row(); print(0-q3.unwrap_err());
let q4=rd1.next_row(); print(0-q4.unwrap_err());
print(rd1.rows_remaining());''',
                  ["false", rgba[:w * 4].hex(),
                   rgba[w * 4:2 * w * 4].hex(), "-1", "-1", "1"]))
    # Palette index out of range on row 1.
    pixels = [[(0,), (1,)], [(5,), (0,)]]
    png = make_png(2, 2, 3, 8, pixels,
                   palette=bytes([255, 0, 0, 0, 255, 0]))
    cases.append((f'''
let o2=png_open_rows(unhex("{png.hex()}"));
let rd2=o2.take();
let q5=rd2.next_row(); let s5=q5.take(); show(s5.take());
let q6=rd2.next_row(); print(0-q6.unwrap_err());''',
                  ["ff0000ff00ff00ff", "-1"]))
    # Adam7 bad filter: buffered fallback errors at open.
    pixels = [[(x, y, 0) for x in range(8)] for y in range(8)]
    png = make_png(8, 8, 2, 8, pixels, interlace=1,
                   raw_override=b"\x05" + b"\0" * 200)
    cases.append((f'''
let o3=png_open_rows(unhex("{png.hex()}"));
print(0-o3.unwrap_err());''', ["-1"]))
    # Cap exceeded at open (err 2), CRC error at open (err 1).
    pixels = [[(0, 0, 0)] * 10 for _ in range(10)]
    png = make_png(10, 10, 2, 8, pixels)
    cases.append((f'''
let o4=png_open_rows_capped(unhex("{png.hex()}"),50);
print(0-o4.unwrap_err());
let o5=png_open_rows_capped(unhex("{png.hex()}"),100);
let rd5=o5.take();
print(rd5.rows_remaining());''', ["-2", "10"]))
    bad_crc = bytearray(png)
    bad_crc[-1] ^= 0xff
    cases.append((f'''
let o6=png_open_rows(unhex("{bytes(bad_crc).hex()}"));
print(0-o6.unwrap_err());''', ["-1"]))
    return cases


def memory_case(tmp):
    """Memory evidence: row decode must not materialize the
    RGBA8 pixel buffer that whole decode does. P4 note:
    with streaming inflate the row path's live memory fell
    further, but peak RSS no longer separates the modes at
    this size (allocator arena retention over row churn,
    runtime allocator), so the primary evidence is the
    heap-audit peak delta, which tracks the pixel-buffer
    allocation absent from the row path; RSS is reported
    and must not exceed whole decode."""
    w = h = 1600
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        for x in range(w):
            raw += bytes([(x + y) % 256, x % 256, y % 256])
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
           + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
           + chunk(b"IEND", b""))
    path = tmp / "big.png"
    path.write_bytes(png)
    want_sum = 0
    for y in range(h):
        for x in range(w):
            want_sum += (x + y) % 256 + x % 256 + y % 256 + 255
    peaks = {}
    audit_peaks = {}
    for mode in ("rows", "whole"):
        if mode == "rows":
            body = r'''
let reader=open_r.take();
print(reader.is_buffered());
let total:long long=0;
while true {
    let row_r=reader.next_row();
    let row=row_r.take();
    if row.is_none() {break;}
    let bytes=row.take();
    for i in range(0,bytes.length()) {
        total=total+(long long)bytes.byte_at(i);
    }
}
print(total);'''
            opener = "png_open_rows(data.clone())"
        else:
            body = r'''
let img=open_r.take();
let total:long long=0;
for i in range(0,img.pixels.length()) {
    total=total+(long long)img.pixels.byte_at(i);
}
print(total);'''
            opener = "png_decode(data.clone())"
        src = ('import "std/nx/png.nx";\n'
               'import "std/nx/io.nx";\n'
               f'let data_r=io_open_read_bytes("{path}",'
               '67108864);\n'
               'let data=data_r.take();\n'
               f'let open_r={opener};\n' + body)
        exe = build(tmp, f"mem_{mode}", src)
        if not exe:
            return
        pid = os.fork()
        if pid == 0:
            os.environ.update(build_env())
            out = os.open(str(tmp / f"mem_{mode}.out"),
                          os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
            os.dup2(out, 1)
            err = os.open(str(tmp / f"mem_{mode}.err"),
                          os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
            os.dup2(err, 2)
            os.execv(str(exe), [str(exe)])
        _, status, ru = os.wait4(pid, 0)
        peaks[mode] = ru.ru_maxrss  # KiB on Linux
        err_text = (tmp / f"mem_{mode}.err").read_text()
        for token in err_text.replace(",", " ").split():
            if token.isdigit():
                audit_peaks[mode] = int(token)
        lines = (tmp / f"mem_{mode}.out").read_text().split()
        check(f"memory {mode} exit", status == 0,
              f"status={status}")
        check(f"memory {mode} checksum",
              lines and lines[-1] == str(want_sum),
              f"lines={lines} want={want_sum}")
        if mode == "rows":
            check("memory rows not buffered",
                  lines and lines[0] == "false", f"lines={lines}")
    if len(peaks) == 2:
        print(f"peak RSS KiB: rows={peaks['rows']} "
              f"whole={peaks['whole']}; heap-audit peak bytes: "
              f"rows={audit_peaks.get('rows')} "
              f"whole={audit_peaks.get('whole')}")
        # Whole decode additionally materializes w*h*4 =
        # 10,240,000 bytes of RGBA8.
        check("memory rows RSS not above whole",
              peaks["rows"] <= peaks["whole"],
              f"rows={peaks['rows']} whole={peaks['whole']}")
        check("memory audit peak delta is pixel buffer",
              audit_peaks.get("whole", 0)
              - audit_peaks.get("rows", 0) > 8000000,
              f"audit={audit_peaks}")


def main():
    tmp = Path(tempfile.mkdtemp(prefix="p2_crypto_png_"))
    rng = random.Random(20261224)

    stmts, expected, diff = aes_cases(rng)
    src = 'import "std/nx/aes.nx";\n' + HELPER + "\n".join(stmts)
    exe = build(tmp, "aes", src)
    if exe:
        lines = run_exe(exe)
        while len(lines) < len(expected):
            lines.append("")
        for i, (got, want) in enumerate(zip(lines, expected)):
            if want == "SKIP":
                continue
            check(f"aes case {i}", got == want,
                  f"got {got[:80]!r} want {want[:80]!r}")

    stmts, expected = png_cases(rng)
    src = ('import "std/nx/png.nx";\n' + HELPER + ROW_HELPER
           + "\n".join(stmts))
    exe = build(tmp, "png", src)
    if exe:
        lines = run_exe(exe)
        while len(lines) < len(expected):
            lines.append("")
        for i, (got, want) in enumerate(zip(lines, expected)):
            check(f"png case {i}", got == want,
                  f"got {got[:80]!r} want {want[:80]!r}")

    neg = png_negative_cases(rng)
    src = ('import "std/nx/png.nx";\n' + HELPER
           + "\n".join(c[0] for c in neg))
    expected = [line for c in neg for line in c[1]]
    exe = build(tmp, "png_neg", src)
    if exe:
        lines = run_exe(exe)
        while len(lines) < len(expected):
            lines.append("")
        for i, (got, want) in enumerate(zip(lines, expected)):
            check(f"png negative {i}", got == want,
                  f"got {got[:80]!r} want {want[:80]!r}")

    memory_case(tmp)

    print(f"p2_crypto_png: {checks - len(failures)}/{checks} PASS"
          f" ({diff} openssl/GHASH differential GCM cases)")
    for f in failures:
        print("FAIL", f)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
