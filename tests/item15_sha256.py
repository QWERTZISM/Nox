#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 15 group C: SHA-256 SHA-NI dispatch differential.

std/sha256_hw.nx adds a runtime-CPUID-detected SHA-NI
compression path behind std/nx/hashlib.nx (>=8 blocks; HMAC
pads, PBKDF2 iterations and padding tails stay scalar).
This suite differential-tests exact digest semantics against
Python hashlib/hmac/pbkdf2 on both paths: auto (SHA-NI on
hosts whose /proc/cpuinfo advertises sha_ni, scalar
elsewhere) and forced scalar via the labelled test hook
sha256_hw_force_scalar_for_test. Padding boundaries
55/56/63/64/65/119/120/128, the 511/512 dispatch threshold,
empty, Persian UTF-8 bytes, incremental hashing, HMAC with
short/long keys and a bulk message, and PBKDF2 are covered.
Not audited crypto; OpenSSL remains the audited path.
"""
import hashlib
import hmac as hmac_mod
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
checks = 0
failures = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")


def pattern(n):
    return bytes((i * 37 + 11) % 251 for i in range(n))


LENGTHS = [0, 1, 2, 3, 55, 56, 57, 63, 64, 65, 119, 120, 127,
           128, 129, 255, 256, 511, 512, 513, 576, 1000, 4096,
           65536]
PERSIAN = "سلام دنیا، این یک آزمون است ۱۲۳"

SRC = r'''
import "std/nx/hashlib.nx";
function hexof(s:String):String {
    let out=String();
    let digits="0123456789abcdef";
    for i in range(0,s.length()) {
        let b=s.byte_at(i);
        out.append_byte(digits[(long long)b/16]);
        out.append_byte(digits[(long long)b%16]);
    }
    return move out;
}
function pattern(n:long long):String {
    let s=String();
    s.resize(n,0);
    for i in range(0,n) {
        s.set_byte(i,(unsigned char)((i*37+11)%251));
    }
    return move s;
}
function show(label:string,value:String):void {
    print(label,value.to_string());
}
function lengths(tag:string):void {
    let lens:long long[]=alloc(24);
    lens[0]=0;lens[1]=1;lens[2]=2;lens[3]=3;lens[4]=55;
    lens[5]=56;lens[6]=57;lens[7]=63;lens[8]=64;lens[9]=65;
    lens[10]=119;lens[11]=120;lens[12]=127;lens[13]=128;
    lens[14]=129;lens[15]=255;lens[16]=256;lens[17]=511;
    lens[18]=512;lens[19]=513;lens[20]=576;lens[21]=1000;
    lens[22]=4096;lens[23]=65536;
    for j in range(0,24) {
        let h=hashlib_sha256_hex(pattern(lens[j]));
        print(tag,lens[j],h.to_string());
    }
}
function main2():void {
    print("path",sha256_hw_path_name());
    lengths("auto");
    let empty=hashlib_sha256_hex(String.from(""));
    show("empty",empty.clone());
    let abc=hashlib_sha256_hex(String.from("abc"));
    show("abc",abc.clone());
    let raw=hashlib_sha256(pattern(1000));
    print("rawlen",raw.length());
    let rawhex=hexof(raw.clone());
    show("raw",rawhex.clone());
    let persian=hashlib_sha256_hex(String.from(
        "سلام دنیا، این یک آزمون است ۱۲۳"));
    show("persian",persian.clone());
    let million=String();
    million.resize(1000000,97);
    let mh=hashlib_sha256_hex(million.clone());
    show("million-a",mh.clone());
    // Incremental: chunked updates across block boundaries.
    let hasher_r=hashlib_new("sha256");
    let hasher=hasher_r.take();
    hasher.update(pattern(100));
    hasher.update(pattern(1000));
    hasher.update(String.from("abc"));
    let inc=hasher.hexdigest();
    show("incremental",inc.clone());
    print("digest-size",hasher.digest_size());
    print("block-size",hasher.block_size());
    let inc2=hasher.hexdigest();
    show("incremental-again",inc2.clone());
    // HMAC: short key, long key (>64, hashed first), empty
    // key/message, bulk message (SHA-NI inside).
    let h1=hashlib_hmac_sha256_hex(String.from("key"),
        String.from("The quick brown fox jumps over the lazy dog"));
    show("hmac-short",h1.clone());
    let longkey=pattern(100);
    let h2=hashlib_hmac_sha256_hex(longkey.clone(),
        pattern(10000));
    show("hmac-longkey-bulk",h2.clone());
    let h3=hashlib_hmac_sha256_hex(String.from(""),
        String.from(""));
    show("hmac-empty",h3.clone());
    // PBKDF2: iteration/dklen spread, long password.
    let p1_r=hashlib_pbkdf2_hmac_sha256(String.from("password"),
        String.from("salt"),1,32);
    let p1=p1_r.take();
    let p1h=hexof(p1.clone());
    show("pbkdf2-1",p1h.clone());
    let p2_r=hashlib_pbkdf2_hmac_sha256(String.from("password"),
        String.from("salt"),100,64);
    let p2=p2_r.take();
    let p2h=hexof(p2.clone());
    show("pbkdf2-100-64",p2h.clone());
    let p3_r=hashlib_pbkdf2_hmac_sha256(pattern(100),
        pattern(64),50,16);
    let p3=p3_r.take();
    let p3h=hexof(p3.clone());
    show("pbkdf2-longpw",p3h.clone());
    // Forced scalar: same digests, labelled path.
    sha256_hw_force_scalar_for_test(true);
    print("path",sha256_hw_path_name());
    lengths("scalar");
    let h2s=hashlib_hmac_sha256_hex(longkey.clone(),
        pattern(10000));
    show("hmac-longkey-bulk-scalar",h2s.clone());
    sha256_hw_force_scalar_for_test(false);
    print("path",sha256_hw_path_name());
    let bulk=hashlib_sha256_hex(pattern(65536));
    show("bulk-auto-again",bulk.clone());
}
main2();
'''


def main():
    cpuinfo = ""
    try:
        cpuinfo = Path("/proc/cpuinfo").read_text()
    except OSError:
        pass
    expect_hw = "sha_ni" in cpuinfo and "ssse3" in cpuinfo
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        src = ROOT / ".item15_sha256.nx"
        src.write_text(SRC)
        exe = tmp / "item15_sha256"
        try:
            t0 = time.perf_counter()
            r = subprocess.run(
                [str(ROOT / "nxc-self"), "build", str(src),
                 "-O2", "-o", str(exe)],
                capture_output=True, text=True, timeout=600,
                cwd=ROOT)
            build_s = time.perf_counter() - t0
        finally:
            src.unlink(missing_ok=True)
        check("build", r.returncode == 0,
              (r.stdout + r.stderr)[:600])
        if r.returncode != 0:
            print(f"item15_sha256: {checks} checks, "
                  f"{len(failures)} failures")
            for f in failures:
                print(f"FAIL {f}")
            return 1
        t0 = time.perf_counter()
        q = subprocess.run([str(exe)], capture_output=True,
                           text=True, timeout=300)
        run_s = time.perf_counter() - t0
        check("run rc", q.returncode == 0,
              f"rc={q.returncode} err={q.stderr[:400]!r}")
        lines = q.stdout.strip().splitlines()
        got = {}
        order = []
        for line in lines:
            parts = line.split(" ")
            if parts[0] in ("auto", "scalar"):
                got[f"{parts[0]}-{parts[1]}"] = parts[2]
            elif parts[0] == "path":
                order.append(parts[1])
            elif len(parts) == 2:
                got[parts[0]] = parts[1]
            else:
                check(f"line shape {line!r}", False)
        want_path = "sha-ni" if expect_hw else "scalar"
        check("path sequence",
              order == [want_path, "scalar", want_path],
              f"got {order} want {want_path}/scalar/{want_path}")
        for tag in ("auto", "scalar"):
            for n in LENGTHS:
                want = hashlib.sha256(pattern(n)).hexdigest()
                check(f"{tag} len {n}",
                      got.get(f"{tag}-{n}") == want,
                      f"got {got.get(f'{tag}-{n}')} want {want}")
        check("empty", got.get("empty") ==
              hashlib.sha256(b"").hexdigest())
        check("abc known vector", got.get("abc") ==
              "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb"
              "410ff61f20015ad")
        check("rawlen", got.get("rawlen") == "32")
        check("raw digest", got.get("raw") ==
              hashlib.sha256(pattern(1000)).hexdigest())
        check("persian", got.get("persian") ==
              hashlib.sha256(PERSIAN.encode()).hexdigest())
        check("million-a known vector", got.get("million-a") ==
              hashlib.sha256(b"a" * 1000000).hexdigest())
        inc = hashlib.sha256(pattern(100) + pattern(1000) +
                             b"abc").hexdigest()
        check("incremental", got.get("incremental") == inc)
        check("incremental again (non-consuming)",
              got.get("incremental-again") == inc)
        check("digest-size", got.get("digest-size") == "32")
        check("block-size", got.get("block-size") == "64")
        check("hmac-short", got.get("hmac-short") == hmac_mod.new(
            b"key",
            b"The quick brown fox jumps over the lazy dog",
            hashlib.sha256).hexdigest())
        bulk_hmac = hmac_mod.new(pattern(100), pattern(10000),
                                 hashlib.sha256).hexdigest()
        check("hmac-longkey-bulk",
              got.get("hmac-longkey-bulk") == bulk_hmac)
        check("hmac-longkey-bulk-scalar",
              got.get("hmac-longkey-bulk-scalar") == bulk_hmac)
        check("hmac-empty", got.get("hmac-empty") == hmac_mod.new(
            b"", b"", hashlib.sha256).hexdigest())
        check("pbkdf2-1", got.get("pbkdf2-1") ==
              hashlib.pbkdf2_hmac("sha256", b"password", b"salt",
                                  1, 32).hex())
        check("pbkdf2-100-64", got.get("pbkdf2-100-64") ==
              hashlib.pbkdf2_hmac("sha256", b"password", b"salt",
                                  100, 64).hex())
        check("pbkdf2-longpw", got.get("pbkdf2-longpw") ==
              hashlib.pbkdf2_hmac("sha256", pattern(100),
                                  pattern(64), 50, 16).hex())
        check("bulk-auto-again", got.get("bulk-auto-again") ==
              hashlib.sha256(pattern(65536)).hexdigest())
        print(f"item15_sha256: build {build_s:.2f}s "
              f"run {run_s:.2f}s path={want_path}")
    for f in failures:
        print(f"FAIL {f}")
    print(f"item15_sha256: {checks} checks, "
          f"{len(failures)} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
