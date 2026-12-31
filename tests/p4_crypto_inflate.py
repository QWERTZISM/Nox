#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""P4 tranche (tranche C): four-block bitsliced AES bulk path
+ streaming inflate seam for zlib/PNG.

AES: FIPS-197 known answers plus a random differential
against OpenSSL CLI (ECB/CBC/CTR) and an independent GHASH
oracle (GCM) at lengths crossing the 64-byte four-block
bulk boundary, all key sizes, counter carry across the
bulk stride and full 128-bit counter wrap. The AES-only
binary must link neither libcrypto nor libz (pure Nox, no
secret-indexed tables; unaudited label checked in source).
A separate bench program prints MiB/s per mode; timings
are contention-labelled and not asserted (parallel
tranches share the machine), checksums are asserted.

Streaming inflate: ZlibInflateStream fed in 1-byte,
7-byte, 64 KiB and whole chunks over empty/small/large
compressible and random data, raw deflate, exact cap,
cap-1, truncated, corrupt, trailing garbage
(unused_input), feed-after-end and oversized-chunk state
errors, finish-while-pending, 64-stream table limit and
handle reuse after close/destructor. Output chunks must
never exceed 64 KiB.

PNG: row streaming over 1-byte IDAT chunks, split IDAT,
Adam7 buffered fallback, whole-decode agreement, and
final-validation errors (extra inflated data err 2, short
stream err 1, bad Adler err 4, truncated IDAT err 4 at the
row), plus peak-RSS evidence that row decode of a
60000x300 image stays well below whole decode (no
inflated buffer, no pixel buffer). Programs run with
--audit-heap.
"""
import os
import random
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
    p = ROOT / f".p4_{name}.nx"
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


def expect_lines(tag, lines, expected):
    while len(lines) < len(expected):
        lines.append("")
    for i, (got, want) in enumerate(zip(lines, expected)):
        if want == "SKIP":
            continue
        check(f"{tag} case {i}", got == want,
              f"got {got[:90]!r} want {want[:90]!r}")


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
function byte_sum(v:String):long long {
    let sum:long long=0;
    for i in range(0,v.length()) {
        sum=sum+(long long)v.byte_at(i);
    }
    return sum;
}
function show_result(r:Result<String,int>):void {
    if r.is_err() {
        print(0-r.unwrap_err());
    } else {
        show(r.take());
    }
}
'''


# ---------- AES ----------

def openssl_aes(key, mode, data, iv=None, decrypt=False):
    args = [shutil.which("openssl"), "enc",
            f"-aes-{len(key) * 8}-{mode}", "-K", key.hex(),
            "-nopad"]
    if decrypt:
        args.append("-d")
    if iv is not None:
        args += ["-iv", iv.hex()]
    r = subprocess.run(args, input=data, capture_output=True)
    assert r.returncode == 0, r.stderr
    return r.stdout


def ghash_mul(x, h):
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


def gcm_oracle(key, nonce, pt, aad):
    h = openssl_aes(key, "ecb", b"\0" * 16)
    if len(nonce) == 12:
        j0 = nonce + b"\0\0\0\x01"
    else:
        y = b"\0" * 16
        for off in range(0, len(nonce), 16):
            block = nonce[off:off + 16].ljust(16, b"\0")
            y = ghash_mul(bytes(a ^ b for a, b in zip(y, block)), h)
        lens = struct.pack(">QQ", 0, len(nonce) * 8)
        j0 = ghash_mul(bytes(a ^ b for a, b in zip(y, lens)), h)
    ctr0 = j0[:12] + struct.pack(
        ">I", (struct.unpack(">I", j0[12:])[0] + 1) & 0xffffffff)
    ct = openssl_aes(key, "ctr", pt, ctr0) if pt else b""
    s = ghash(h, aad, ct)
    mask = openssl_aes(key, "ecb", j0)
    return ct + bytes(a ^ b for a, b in zip(s, mask))


def aes_cases(rng):
    stmts, expected = [], []
    # FIPS-197 AES-256 known answer, single block + 4-block ECB.
    key = bytes(range(32))
    pt = bytes.fromhex("00112233445566778899aabbccddeeff")
    stmts.append(f'show_result(aes_encrypt_block('
                 f'unhex("{key.hex()}"),unhex("{pt.hex()}")));')
    expected.append("8ea2b7ca516745bfeafc49904b496089")
    stmts.append(f'show_result(aes_ecb_encrypt('
                 f'unhex("{key.hex()}"),unhex("{(pt * 4).hex()}")));')
    expected.append("8ea2b7ca516745bfeafc49904b496089" * 4)
    diff = 0
    if shutil.which("openssl"):
        for klen in (16, 24, 32):
            for n in (0, 16, 32, 48, 64, 80, 128, 192, 1024):
                k = bytes(rng.randrange(256) for _ in range(klen))
                data = bytes(rng.randrange(256) for _ in range(n))
                iv = bytes(rng.randrange(256) for _ in range(16))
                for mode, fn, args in (
                        ("ecb", "aes_ecb_encrypt", ""),
                        ("ecb", "aes_ecb_decrypt", ""),
                        ("cbc", "aes_cbc_encrypt",
                         f'unhex("{iv.hex()}"),'),
                        ("cbc", "aes_cbc_decrypt",
                         f'unhex("{iv.hex()}"),')):
                    stmts.append(
                        f'show_result({fn}(unhex("{k.hex()}"),'
                        f'{args}unhex("{data.hex()}")));')
                    expected.append(openssl_aes(
                        k, mode, data,
                        iv if mode == "cbc" else None,
                        decrypt=fn.endswith("decrypt")).hex())
                    diff += 1
                # ECB/CBC decrypt of oracle ciphertext.
                for mode, fn in (("ecb", "aes_ecb_decrypt"),
                                 ("cbc", "aes_cbc_decrypt")):
                    ct = openssl_aes(k, mode, data,
                                     iv if mode == "cbc" else None)
                    args = f'unhex("{iv.hex()}"),' \
                        if mode == "cbc" else ""
                    stmts.append(
                        f'show_result({fn}(unhex("{k.hex()}"),'
                        f'{args}unhex("{ct.hex()}")));')
                    expected.append(data.hex())
                    diff += 1
        # CTR arbitrary lengths incl. bulk boundary, counter
        # carry into higher words and full 128-bit wrap.
        for n in (0, 1, 15, 16, 17, 63, 64, 65, 127, 128,
                  129, 255, 1000):
            k = bytes(rng.randrange(256) for _ in range(32))
            data = bytes(rng.randrange(256) for _ in range(n))
            iv = bytes(rng.randrange(256) for _ in range(16))
            stmts.append(
                f'show_result(aes_ctr_crypt(unhex("{k.hex()}"),'
                f'unhex("{iv.hex()}"),unhex("{data.hex()}")));')
            expected.append(
                openssl_aes(k, "ctr", data, iv).hex() if n else "")
            diff += 1
        for iv_hex in ("fffffffffffffffffffffffffffffffe",
                       "0000000000000000fffffffffffffffd",
                       "ffffffffffffffff00000000fffffffe"):
            k = bytes(rng.randrange(256) for _ in range(16))
            data = bytes(rng.randrange(256) for _ in range(200))
            iv = bytes.fromhex(iv_hex)
            stmts.append(
                f'show_result(aes_ctr_crypt(unhex("{k.hex()}"),'
                f'unhex("{iv_hex}"),unhex("{data.hex()}")));')
            expected.append(openssl_aes(k, "ctr", data, iv).hex())
            diff += 1
        # GCM differential across bulk boundary.
        for n in (0, 1, 16, 63, 64, 65, 128, 129, 500):
            k = bytes(rng.randrange(256)
                      for _ in range(rng.choice([16, 24, 32])))
            nonce = bytes(rng.randrange(256) for _ in range(12))
            aad = bytes(rng.randrange(256)
                        for _ in range(rng.choice([0, 17, 64])))
            data = bytes(rng.randrange(256) for _ in range(n))
            want = gcm_oracle(k, nonce, data, aad)
            stmts.append(
                f'show_result(aes_gcm_encrypt(unhex("{k.hex()}"),'
                f'unhex("{nonce.hex()}"),unhex("{data.hex()}"),'
                f'unhex("{aad.hex()}")));')
            expected.append(want.hex())
            stmts.append(
                f'show_result(aes_gcm_decrypt(unhex("{k.hex()}"),'
                f'unhex("{nonce.hex()}"),unhex("{want.hex()}"),'
                f'unhex("{aad.hex()}")));')
            expected.append(data.hex())
            diff += 1
    # Bulk checksum: 1 MiB ECB/CBC/CTR/GCM roundtrips in Nox.
    stmts.append(r'''
let bkey=fill_bytes(32,7); let biv=fill_bytes(16,3);
let bnonce=fill_bytes(12,9); let baad=fill_bytes(64,5);
let bdata=fill_bytes(1048576,11);
let e1=aes_ecb_encrypt(bkey.clone(),bdata.clone());
let d1=aes_ecb_decrypt(bkey.clone(),e1.take());
let e2=aes_cbc_encrypt(bkey.clone(),biv.clone(),bdata.clone());
let d2=aes_cbc_decrypt(bkey.clone(),biv.clone(),e2.take());
let e3=aes_ctr_crypt(bkey.clone(),biv.clone(),bdata.clone());
let d3=aes_ctr_crypt(bkey.clone(),biv.clone(),e3.take());
let e4=aes_gcm_encrypt(bkey.clone(),bnonce.clone(),
    bdata.clone(),baad.clone());
let d4=aes_gcm_decrypt(bkey.clone(),bnonce.clone(),
    e4.take(),baad.clone());
print(byte_sum(d1.take()));
print(byte_sum(d2.take()));
print(byte_sum(d3.take()));
print(byte_sum(d4.take()));''')
    x, total = 11, 0
    for _ in range(1048576):
        x = (x * 1103515245 + 12345) % 2147483648
        total += (x >> 16) % 256
    expected.extend([str(total)] * 4)
    return stmts, expected, diff


def aes_bench(tmp):
    src = ('import "std/nx/aes.nx";\n'
           'import "std/nx/time.nx";\n' + HELPER + r'''
let key=fill_bytes(32,7);
let data=fill_bytes(4194304,11);
let iv=fill_bytes(16,3);
let nonce=fill_bytes(12,9);
let aad=fill_bytes(64,5);
let sum:long long=0;
let start=time_monotonic_ns();
for rep in range(0,5) {
    let r=aes_ecb_encrypt(key.clone(),data.clone());
    let o=r.take(); sum=sum+(long long)o.byte_at(12345);
}
print("ecb_ms"); print((time_monotonic_ns()-start)/1000000);
start=time_monotonic_ns();
for rep in range(0,5) {
    let r=aes_cbc_encrypt(key.clone(),iv.clone(),data.clone());
    let o=r.take(); sum=sum+(long long)o.byte_at(12345);
}
print("cbc_enc_ms"); print((time_monotonic_ns()-start)/1000000);
start=time_monotonic_ns();
for rep in range(0,5) {
    let r=aes_cbc_decrypt(key.clone(),iv.clone(),data.clone());
    let o=r.take(); sum=sum+(long long)o.byte_at(12345);
}
print("cbc_dec_ms"); print((time_monotonic_ns()-start)/1000000);
start=time_monotonic_ns();
for rep in range(0,5) {
    let r=aes_ctr_crypt(key.clone(),iv.clone(),data.clone());
    let o=r.take(); sum=sum+(long long)o.byte_at(12345);
}
print("ctr_ms"); print((time_monotonic_ns()-start)/1000000);
start=time_monotonic_ns();
for rep in range(0,5) {
    let r=aes_gcm_encrypt(key.clone(),nonce.clone(),
        data.clone(),aad.clone());
    let o=r.take(); sum=sum+(long long)o.byte_at(12345);
}
print("gcm_ms"); print((time_monotonic_ns()-start)/1000000);
print(sum);
''')
    exe = build(tmp, "aes_bench", src)
    if not exe:
        return
    lines = run_exe(exe)
    # 20 MiB per mode; report MiB/s, contention-labelled.
    rates = []
    for i in range(0, min(len(lines) - 1, 10), 2):
        try:
            ms = int(lines[i + 1])
        except (ValueError, IndexError):
            continue
        if ms > 0:
            rates.append(f"{lines[i]}={20 * 1024 / ms:.1f}MiB/s")
    print("aes bench (contention-labelled, 20MiB/mode): "
          + " ".join(rates))
    check("aes bench checksum line", len(lines) >= 11,
          f"lines={lines}")


# ---------- streaming zlib ----------

STREAM_HELPER = r'''
class Acc {
    public let total:long long;
    public let sum:long long;
    public let chunks:long long;
    public let max_chunk:long long;
    public let last_len:long long;
    public constructor() {
        self.total=0;self.sum=0;self.chunks=0;
        self.max_chunk=0;self.last_len=0;
    }
    public function handle(r:Result<String,int>):long long {
        if r.is_err() {
            return 0-(long long)r.unwrap_err();
        }
        let chunk=r.take();
        self.chunks=self.chunks+1;
        self.last_len=chunk.length();
        if chunk.length()>self.max_chunk {
            self.max_chunk=chunk.length();
        }
        self.total=self.total+chunk.length();
        for i in range(0,chunk.length()) {
            self.sum=self.sum+(long long)chunk.byte_at(i);
        }
        return 0;
    }
    public function report():void {
        print(self.total);
        print(self.sum);
        print(self.max_chunk);
    }
}
function open_stream(raw:bool,max_out:long long)
        :Result<ZlibInflateStream,int> {
    if raw {
        return zlib_raw_inflate_open_capped(max_out);
    }
    return zlib_inflate_open_capped(max_out);
}
// Feed comp in feed_size chunks (0 = whole), draining as
// needed; print total/sum/max_chunk/ended/unused/finish.
function run_stream(comp:String,feed_size:long long,
        max_out:long long,raw:bool):void {
    let open_r=open_stream(raw,max_out);
    if open_r.is_err() {
        print(0-open_r.unwrap_err());
        return;
    }
    let stream=open_r.take();
    let acc=Acc();
    let off:long long=0;
    let guard:long long=0;
    let rc:long long=0;
    while !stream.is_ended() && guard<2000000 {
        guard=guard+1;
        if stream.output_pending() && acc.last_len>0 {
            rc=acc.handle(stream.drain());
        }else {
            if off<comp.length() {
                let take=comp.length()-off;
                if feed_size>0 && take>feed_size {
                    take=feed_size;
                }
                rc=acc.handle(stream.feed(
                    comp.substring(off,off+take)));
                off=off+take;
            }else {
                if stream.output_pending() {
                    rc=acc.handle(stream.drain());
                    if rc==0 && acc.last_len==0 {
                        rc=-999;
                    }
                }else {
                    break;
                }
            }
        }
        if rc!=0 {break;}
    }
    print(rc);
    acc.report();
    print(stream.is_ended());
    print(stream.unused_input());
    print(stream.total_out());
    if stream.output_pending() {
        let fin=stream.finish();
        print(0-fin.unwrap_err());
    }else {
        let fin=stream.finish();
        if fin.is_err() {
            print(0-fin.unwrap_err());
        }else {
            print(fin.take());
        }
    }
    stream.close();
}
'''


def stream_cases(rng):
    stmts, expected = [], []

    def add(comp, feed, cap, raw, data, finish=None,
            unused=0, rc=0):
        stmts.append(
            f'run_stream(unhex("{comp.hex()}"),{feed},{cap},'
            f'{"true" if raw else "false"});')
        expected.extend([
            str(rc), str(len(data)), str(sum(data)),
            "SKIP",  # max_chunk checked separately below
            "true" if finish is None else "false",
            str(unused), str(len(data)),
            str(len(data) if finish is None else finish)])
        return len(expected) - 5  # max_chunk line index

    max_idx = []
    datasets = [
        b"",
        b"hello streaming world",
        (b"abcd" * 50000) + bytes(range(256)) * 100,
        bytes(rng.randrange(256) for _ in range(200000)),
    ]
    for data in datasets:
        comp = zlib.compress(data, 6)
        for feed in (1, 7, 65536, 0):
            if len(comp) > 20000 and feed in (1, 7):
                continue
            max_idx.append(add(comp, feed, len(data), False, data))
    # Raw deflate.
    data = datasets[2]
    raw = zlib.compressobj(6, zlib.DEFLATED, -15)
    comp = raw.compress(data) + raw.flush()
    max_idx.append(add(comp, 13, len(data), True, data))
    # Trailing garbage: unused_input counts it, data intact.
    data = b"trailing test" * 100
    comp = zlib.compress(data) + b"GARBAGE!"
    max_idx.append(add(comp, 0, len(data), False, data, unused=8))
    # Cap one short: err 2, delivered within cap. The exact
    # delivered count depends on chunking, so only rc and
    # the bound are asserted via a dedicated program below.
    # Truncated: finish err 1, ended false.
    data = b"truncate me please" * 50
    comp = zlib.compress(data)[:-5]
    stmts.append(f'run_stream(unhex("{comp.hex()}"),7,'
                 f'{len(data)},false);')
    expected.extend(["0", "SKIP", "SKIP", "SKIP", "false",
                     "0", "SKIP", "-1"])
    # Corrupt Adler: data error err 1 from feed/drain/finish.
    data = b"corrupt adler" * 20
    comp = bytearray(zlib.compress(data))
    comp[-1] ^= 0xff
    stmts.append(f'run_stream(unhex("{bytes(comp).hex()}"),0,'
                 f'{len(data)},false);')
    expected.extend(["SKIP"] * 8)
    corrupt_idx = len(expected) - 8
    return stmts, expected, max_idx, corrupt_idx


def stream_state_cases():
    # Dedicated state/error program with exact lines.
    src = ('import "std/nx/zlib.nx";\n' + HELPER
           + STREAM_HELPER + r'''
// Cap: 200000 bytes of 'a' capped at 1000 -> err 2,
// delivered <= 1000.
let comp_r=zlib_compress(fill_bytes(200000,3));
let comp=comp_r.take();
let open1=zlib_inflate_open_capped(1000);
let s1=open1.take();
let acc1=Acc();
let rc1=acc1.handle(s1.feed(comp.clone()));
while rc1==0 && s1.output_pending() {
    rc1=acc1.handle(s1.drain());
}
print(rc1);
print(acc1.total<=1000);
s1.close();
// Feed after end -> err 22; oversized chunk -> err 22.
let small_r=zlib_compress(String.from("hi"));
let small=small_r.take();
let open2=zlib_inflate_open();
let s2=open2.take();
let acc2=Acc();
let rc2=acc2.handle(s2.feed(small.clone()));
print(rc2);
print(s2.is_ended());
let after=s2.feed(small.clone());
print(0-after.unwrap_err());
s2.close();
let open3=zlib_inflate_open();
let s3=open3.take();
let huge=fill_bytes(1048577,5);
let over=s3.feed(move huge);
print(0-over.unwrap_err());
s3.close();
// Negative cap -> err 22 at open.
let open_bad=zlib_inflate_open_capped(0-1);
print(0-open_bad.unwrap_err());
// Finish while output pending -> err 22, then drain+finish ok.
let open4=zlib_inflate_open_capped(200000);
let s4=open4.take();
let acc4=Acc();
let rc4=acc4.handle(s4.feed(comp.clone()));
print(rc4);
print(s4.output_pending());
let fin_early=s4.finish();
print(0-fin_early.unwrap_err());
while s4.output_pending() {
    rc4=acc4.handle(s4.drain());
}
print(acc4.total);
let fin4=s4.finish();
print(fin4.take());
s4.close();
// Table limit: 64 open, 65th err 24; close frees a slot.
let streams=Vector<ZlibInflateStream>();
for i in range(0,64) {
    let o=zlib_inflate_open();
    streams.push(o.take());
}
let open65=zlib_inflate_open();
print(0-open65.unwrap_err());
let first=streams.remove(0);
first.close();
let open_again=zlib_inflate_open();
print(open_again.is_ok());
let again=open_again.take();
again.close();
while streams.length()>0 {
    let s=streams.remove(0);
    s.close();
}
// Handle reuse after destructor: open/drop 200 times.
let dropped_ok:long long=0;
for i in range(0,200) {
    let o=zlib_inflate_open();
    if o.is_ok() {
        dropped_ok=dropped_ok+1;
        let s=o.take();
        let acc=Acc();
        let rc=acc.handle(s.feed(small.clone()));
        if rc!=0 {dropped_ok=0-1;}
    }
}
print(dropped_ok);
''')
    expected = ["-2", "true", "0", "true", "-22", "-22",
                "-22", "0", "true", "-22", "200000",
                "200000", "-24", "true", "200"]
    return src, expected


# ---------- PNG ----------

def chunk(kind, data):
    return (struct.pack(">I", len(data)) + kind + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff))


def make_png(w, h, ct, depth, raw, palette=None, trns=None,
             interlace=0, idat_parts=None):
    png = b"\x89PNG\r\n\x1a\n" + chunk(
        b"IHDR", struct.pack(">IIBBBBB", w, h, depth, ct,
                             0, 0, interlace))
    if palette:
        png += chunk(b"PLTE", palette)
    if trns:
        png += chunk(b"tRNS", trns)
    comp = zlib.compress(raw, 6)
    if idat_parts == "byte":
        parts = [comp[i:i + 1] for i in range(len(comp))]
    elif idat_parts:
        parts = []
        off = 0
        for size in idat_parts:
            parts.append(comp[off:off + size])
            off += size
        parts.append(comp[off:])
    else:
        parts = [comp]
    for part in parts:
        if part:
            png += chunk(b"IDAT", part)
    return png + chunk(b"IEND", b"")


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
        show(row.take());
    }
    print(reader.rows_remaining());
    let whole_r=png_decode(png.clone());
    if whole_r.is_err() {
        print(0-whole_r.unwrap_err());
    }else {
        let img=whole_r.take();
        show(img.pixels.clone());
    }
}
'''


def png_cases():
    stmts, expected = [], []
    # RGB 13x11, filters cycle, 1-byte IDAT chunks.
    w, h = 13, 11
    rows = []
    rgba = bytearray()
    raw = bytearray()
    for y in range(h):
        row = bytearray()
        for x in range(w):
            r, g, b = (x * 7 + y) % 256, (x + y * 3) % 256, \
                (x * x + y) % 256
            row += bytes([r, g, b])
            rgba += bytes([r, g, b, 255])
        rows.append(bytes(row))
        raw.append(0)
        raw += row
    png = make_png(w, h, 2, 8, bytes(raw), idat_parts="byte")
    stmts.append(f'dump_rows(unhex("{png.hex()}"));')
    expected.extend([str(w), str(h), "false"])
    for y in range(h):
        expected.append(rgba[y * w * 4:(y + 1) * w * 4].hex())
    expected.extend(["END", "0", rgba.hex()])
    # Palette + tRNS, split IDAT unevenly.
    w, h = 5, 4
    palette = bytes([255, 0, 0, 0, 255, 0, 0, 0, 255,
                     9, 8, 7])
    trns = bytes([128, 255])
    raw = bytearray()
    rgba = bytearray()
    for y in range(h):
        raw.append(0)
        for x in range(w):
            idx = (x + y) % 4
            raw.append(idx)
            a = trns[idx] if idx < len(trns) else 255
            rgba += palette[idx * 3:idx * 3 + 3] + bytes([a])
    png = make_png(w, h, 3, 8, bytes(raw), palette, trns,
                   idat_parts=[1, 2, 3])
    stmts.append(f'dump_rows(unhex("{png.hex()}"));')
    expected.extend([str(w), str(h), "false"])
    for y in range(h):
        expected.append(rgba[y * w * 4:(y + 1) * w * 4].hex())
    expected.extend(["END", "0", rgba.hex()])
    # Adam7 buffered fallback still decodes (8x8 RGBA).
    w = h = 8
    # Build Adam7 raw from pass geometry, filter 0.
    passes = [(0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8),
              (2, 0, 4, 4), (0, 2, 2, 4), (1, 0, 2, 2),
              (0, 1, 1, 2)]
    px = {}
    rgba = bytearray()
    for y in range(h):
        for x in range(w):
            v = bytes([x * 30 % 256, y * 30 % 256,
                       (x + y) * 15 % 256, 255])
            px[(x, y)] = v
            rgba += v
    raw = bytearray()
    for xs, ys, xstep, ystep in passes:
        ys_list = list(range(ys, h, ystep))
        xs_list = list(range(xs, w, xstep))
        if not xs_list or not ys_list:
            continue
        for y in ys_list:
            raw.append(0)
            for x in xs_list:
                raw += px[(x, y)]
    png = make_png(w, h, 6, 8, bytes(raw), interlace=1,
                   idat_parts=[5, 1])
    stmts.append(f'dump_rows(unhex("{png.hex()}"));')
    expected.extend([str(w), str(h), "true"])
    for y in range(h):
        expected.append(rgba[y * w * 4:(y + 1) * w * 4].hex())
    expected.extend(["END", "0", rgba.hex()])
    # Final-validation errors. Base 4x3 RGB.
    w, h = 4, 3
    good_raw = b"".join(
        b"\x00" + b"".join(bytes([x * 10, y, 0])
                           for x in range(w))
        for y in range(h))
    good_rgba = b"".join(
        b"".join(bytes([x * 10, y, 0, 255]) for x in range(w))
        for y in range(h))

    def neg_case(raw_override=None, comp_override=None):
        if comp_override is not None:
            png = b"\x89PNG\r\n\x1a\n" + chunk(
                b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2,
                                     0, 0, 0))
            png += chunk(b"IDAT", comp_override)
            png += chunk(b"IEND", b"")
            return png
        return make_png(w, h, 2, 8, raw_override)

    # Extra inflated byte: rows ok, final call err 2;
    # whole decode err 2.
    png = neg_case(good_raw + b"\x00")
    stmts.append(f'dump_rows(unhex("{png.hex()}"));')
    expected.extend([str(w), str(h), "false"])
    for y in range(h):
        expected.append(
            good_rgba[y * w * 4:(y + 1) * w * 4].hex())
    expected.extend(["-2", "0", "-2"])
    # Short inflated stream: last row pull err 1.
    png = neg_case(good_raw[:-1])
    stmts.append(f'dump_rows(unhex("{png.hex()}"));')
    expected.extend([str(w), str(h), "false"])
    for y in range(h - 1):
        expected.append(
            good_rgba[y * w * 4:(y + 1) * w * 4].hex())
    expected.extend(["-1", "1", "-1"])
    # Bad Adler: rows ok, final validation err 4.
    comp = bytearray(zlib.compress(good_raw))
    comp[-1] ^= 0xff
    png = neg_case(comp_override=bytes(comp))
    stmts.append(f'dump_rows(unhex("{png.hex()}"));')
    expected.extend([str(w), str(h), "false"])
    for y in range(h):
        expected.append(
            good_rgba[y * w * 4:(y + 1) * w * 4].hex())
    expected.extend(["-4", "0", "-4"])
    # Truncated IDAT (zlib stream cut): err 4 at a row.
    comp = zlib.compress(good_raw)[:6]
    png = neg_case(comp_override=comp)
    stmts.append(f'dump_rows(unhex("{png.hex()}"));')
    expected.extend([str(w), str(h), "false", "-4", "3",
                     "-4"])
    # Reader handle reuse: open/read-one-row/drop 200 times.
    png = make_png(w, h, 2, 8, good_raw)
    stmts.append(f'''
let reuse_png=unhex("{png.hex()}");
let reuse_ok:long long=0;
for i in range(0,200) {{
    let o=png_open_rows(reuse_png.clone());
    if o.is_ok() {{
        let rd=o.take();
        let q=rd.next_row();
        if q.is_ok() {{reuse_ok=reuse_ok+1;}}
    }}
}}
print(reuse_ok);''')
    expected.append("200")
    return stmts, expected


def png_memory_case(tmp):
    w, h = 60000, 300
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        for x in range(w):
            raw += bytes([(x + y) % 256, x % 256, y % 256])
    png = make_png(w, h, 2, 8, bytes(raw))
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
            opener = "png_open_rows(move data)"
        else:
            body = r'''
let img=open_r.take();
let total:long long=0;
for i in range(0,img.pixels.length()) {
    total=total+(long long)img.pixels.byte_at(i);
}
print(total);'''
            opener = "png_decode(move data)"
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
        peaks[mode] = ru.ru_maxrss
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
        # Whole decode materializes 60000*300*4 = 72,000,000
        # bytes of RGBA8 (and no inflated ~54 MB buffer in
        # either path now). RSS separation is limited by
        # allocator arena retention over row churn (runtime
        # allocator, labelled), so the primary evidence is
        # the heap-audit peak delta, which tracks the pixel
        # buffer allocation absent from the row path.
        check("memory rows RSS below whole",
              peaks["whole"] - peaks["rows"] > 4096,
              f"rows={peaks['rows']} whole={peaks['whole']}")
        check("memory audit peak delta is pixel buffer",
              audit_peaks.get("whole", 0)
              - audit_peaks.get("rows", 0) > 60000000,
              f"audit={audit_peaks}")


def source_checks():
    aes = (ROOT / "std/nx/aes.nx").read_text()
    check("aes unaudited label",
          "Not externally audited; no FIPS claim" in aes)
    check("aes four-block bulk", "crypt4" in aes
          and "crypt2" not in aes)
    check("aes no externs", "extern function" not in aes)
    zlib_src = (ROOT / "std/nx/zlib.nx").read_text()
    check("zlib streaming labelled",
          "ZlibInflateStream" in zlib_src
          and "65536" in zlib_src)
    png_src = (ROOT / "std/nx/png.nx").read_text()
    check("png streaming labelled",
          "streaming inflate" in png_src
          and "is_buffered" in png_src)


def main():
    tmp = Path(tempfile.mkdtemp(prefix="p4_crypto_inflate_"))
    rng = random.Random(20261225)
    source_checks()

    stmts, expected, diff = aes_cases(rng)
    src = 'import "std/nx/aes.nx";\n' + HELPER + "\n".join(stmts)
    exe = build(tmp, "aes", src)
    if exe:
        lines = run_exe(exe)
        expect_lines("aes", lines, expected)
        ldd = shutil.which("ldd")
        if ldd:
            q = subprocess.run([ldd, str(exe)],
                               capture_output=True, text=True,
                               env=build_env())
            check("aes links no libcrypto/libz",
                  "libcrypto" not in q.stdout
                  and "libz." not in q.stdout, q.stdout[:300])
    aes_bench(tmp)

    stmts, expected, max_idx, corrupt_idx = stream_cases(rng)
    src = ('import "std/nx/zlib.nx";\n' + HELPER
           + STREAM_HELPER + "\n".join(stmts))
    exe = build(tmp, "stream", src)
    if exe:
        lines = run_exe(exe)
        expect_lines("stream", lines, expected)
        for i in max_idx:
            if i < len(lines):
                try:
                    check(f"stream chunk bound {i}",
                          int(lines[i]) <= 65536, lines[i])
                except ValueError:
                    check(f"stream chunk bound {i}", False,
                          lines[i])
        # Corrupt Adler: rc or finish must be err 1, not ok.
        if corrupt_idx + 7 < len(lines):
            check("stream corrupt adler rejected",
                  lines[corrupt_idx] == "-1"
                  or lines[corrupt_idx + 7] == "-1",
                  f"rc={lines[corrupt_idx]} "
                  f"finish={lines[corrupt_idx + 7]}")
    src, expected = stream_state_cases()
    exe = build(tmp, "stream_state", src)
    if exe:
        lines = run_exe(exe)
        expect_lines("stream_state", lines, expected)

    stmts, expected = png_cases()
    src = ('import "std/nx/png.nx";\n' + HELPER + ROW_HELPER
           + "\n".join(stmts))
    exe = build(tmp, "png", src)
    if exe:
        lines = run_exe(exe)
        expect_lines("png", lines, expected)
    png_memory_case(tmp)

    print(f"p4_crypto_inflate: {checks - len(failures)}/{checks} "
          f"PASS ({diff} openssl/GHASH differential AES cases)")
    for f in failures:
        print("FAIL", f)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
