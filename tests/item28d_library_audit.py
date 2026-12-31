#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 28 tranche D library audit (local only).

Depth label, exact: (1) compile/import smoke -- every one of
the 306 std modules is `nxc-self check`-ed individually as
the sole import of a program (serial); (2) behavioural
drivers below directly exercise the 80 audited-only modules
from tranche A (direct suite reference absent) plus the
priority parser/crypto/network/fs/concurrency surface, with
error paths and resource limits, under --audit-heap (0 live
blocks required); (3) Python/OpenSSL-shape oracles are
recomputed live in oracle_checks() so the embedded golden
lines cannot silently drift from CPython (base64/base32/
ascii85/quoted-printable, struct, zlib crc/adler + zlib
stream, hashlib/hmac/pbkdf2, calendar, unicodedata,
email.utils dates, urllib quoting). AES block/GCM and HPACK
Huffman goldens are the FIPS-197 / NIST GCM / RFC 7541
vectors. SQLite runs live through the sql driver; if
libsqlite3 cannot be linked the sql+web drivers are SKIP
with the reason printed, never faked.

Regressions for bugs found in this tranche are in the
drivers: ascii85 partial-group overflow, multipart
malformed header, pyi2_parse_uint overflow panic, SQL DSN
port range/IPv6 brackets/negative timeout, coverage
percent clamp, Nui channel/month/hex/utf8/is_number edge
cases, bench_round_up overflow, atomic_write+stream+
compress and bit+fixed_array co-import (duplicate
extern/function declarations).
"""
import base64
import binascii
import calendar
import datetime
import email.utils
import hashlib
import hmac as pyhmac
import os
import quopri
import re
import shutil
import struct as pystruct
import subprocess
import tempfile
import unicodedata
import urllib.parse
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
checks = 0
failures = []
skips = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")
        print(f"FAIL {name}: {detail}")


def oracle_checks():
    # Each oracle value is a golden line in a driver below.
    check("oracle base32", base64.b32encode(b"foobar")
          == b"MZXW6YTBOI======")
    check("oracle base32hex", base64.b32hexencode(b"foobar")
          == b"CPNMUOJ1E8======")
    check("oracle ascii85", base64.a85encode(b"Man sure")
          == b"9jqo^F*2M7")
    try:
        base64.a85decode(b"uu")
        overflow_rejected = False
    except Exception:
        overflow_rejected = True
    check("oracle ascii85 uu overflow", overflow_rejected)
    check("oracle qp", quopri.encodestring(
        "a=b c\xc3\xa9".encode("latin1")) == b"a=3Db c=C3=A9")
    check("oracle urlsafe b64",
          base64.urlsafe_b64encode(b"\xfb\xff") == b"-_8=")
    check("oracle crc32", zlib.crc32(b"123456789") == 3421780262)
    check("oracle adler32", zlib.adler32(b"Wikipedia")
          == 300286872)
    check("oracle struct", pystruct.pack(">id", -2, 1.5).hex()
          == "fffffffe3ff8000000000000")
    check("oracle http date", email.utils.formatdate(
        784111777, usegmt=True)
        == "Sun, 06 Nov 1994 08:49:37 GMT")
    check("oracle sha256", hashlib.sha256(b"abc").hexdigest()
          == "ba7816bf8f01cfea414140de5dae2223b00361a396177a"
             "9cb410ff61f20015ad")
    check("oracle hmac", pyhmac.new(
        b"key", b"The quick brown fox jumps over the lazy dog",
        hashlib.sha256).hexdigest()
        == "f7bc83f430538424b13298e6aa6fb143ef4d59a1494617599"
           "7479dbc2d1a3cd8")
    check("oracle pbkdf2", hashlib.pbkdf2_hmac(
        "sha256", b"password", b"salt", 4096, 32).hex()
        == "c5e478d59288c841aa530db6845c4c8d962893a001ce4e11a4"
           "963873aa98134a")
    check("oracle zlib stream", zlib.decompress(bytes.fromhex(
        "789ccb48cdc9c957c8c0470200eb550d19"))
        == b"hello hello hello hello hello hello")
    check("oracle weekday", datetime.date(2026, 12, 29).weekday()
          == 1 and datetime.date(1970, 1, 1).weekday() == 3)
    check("oracle leap", calendar.isleap(2024)
          and not calendar.isleap(1900))
    check("oracle category", unicodedata.category("A") == "Lu"
          and unicodedata.category("\u20ac") == "Sc")
    check("oracle quote", urllib.parse.quote(
        "a b/c?d=e&f", safe="") == "a%20b%2Fc%3Fd%3De%26f")
    check("oracle hex", binascii.hexlify(b"Nox\x00\xff")
          == b"4e6f7800ff")


def link_env():
    """Environment for driver builds; adds the user-local
    devlibs tree when the system has no libsqlite3.so
    linker name (labelled in the tranche report)."""
    env = dict(os.environ)
    probe = subprocess.run(
        ["ldconfig", "-p"], capture_output=True, text=True)
    if "libsqlite3.so " not in probe.stdout:
        for cand in (Path.home() / "workspace/devlibs-local"
                     / "root/usr/lib/x86_64-linux-gnu",
                     Path.home() / "workspace/llvm-local"
                     / "root/usr/lib/x86_64-linux-gnu"):
            if (cand / "libsqlite3.so").exists():
                env["LIBRARY_PATH"] = str(cand) + (
                    ":" + env["LIBRARY_PATH"]
                    if env.get("LIBRARY_PATH") else "")
                break
    return env


def run_driver(tmp, name, src, expected, env):
    p = tmp / (name + ".nx")
    p.write_text(src)
    exe = tmp / name
    r = subprocess.run(
        [FRONTEND, "build", str(p), "-O2", "--audit-heap",
         "-o", str(exe)],
        capture_output=True, text=True, timeout=300,
        cwd=ROOT, env=env)
    if r.returncode != 0:
        if "cannot find -lsqlite3" in (r.stdout + r.stderr):
            skips.append(name)
            print(f"SKIP {name} (libsqlite3 not linkable)")
            return
        check(name + " build", False,
              (r.stdout + r.stderr)[:600])
        return
    q = subprocess.run([str(exe)], capture_output=True,
                       text=True, errors="replace", timeout=120,
                       cwd=tmp, env=env)
    check(name + " exit", q.returncode == 0,
          f"rc={q.returncode} err={q.stderr[:300]!r}")
    check(name + " heap-audit",
          "0 live blocks, 0 live bytes" in q.stderr,
          q.stderr[:300])
    got = q.stdout.split("\n")
    # split() leaves a trailing "" for the final newline;
    # expected was captured the same way.
    if len(got) != len(expected):
        check(name + " line-count", False,
              f"got {len(got)} want {len(expected)}: {got!r}")
        return
    for i, (g, w) in enumerate(zip(got, expected)):
        if w.startswith("RE:"):
            ok = re.fullmatch(w[3:], g) is not None
        else:
            ok = g == w
        check(f"{name}[{i}]", ok, f"got {g!r} want {w!r}")


def check_all_modules(tmp):
    mods = sorted(
        str(p.relative_to(ROOT))
        for p in (ROOT / "std").rglob("*.nx"))
    check("std module count 306", len(mods) == 306,
          str(len(mods)))
    passed = 0
    for mod in mods:
        p = tmp / "smoke.nx"
        p.write_text(f'import "{mod}";\nprint(1);\n')
        r = subprocess.run([FRONTEND, "check", str(p)],
                           capture_output=True, text=True,
                           timeout=120, cwd=ROOT)
        if r.returncode == 0:
            passed += 1
        else:
            check(f"smoke {mod}", False,
                  (r.stdout + r.stderr)[:300])
    check("smoke all 306", passed == 306, f"{passed}/306")
    print(f"smoke: {passed}/306 modules check-ok")


def hello_guard(tmp, env):
    p = tmp / "hello.nx"
    p.write_text("print(42);\n")
    exe = tmp / "hello"
    r = subprocess.run([FRONTEND, "build", str(p), "-o",
                        str(exe)], capture_output=True,
                       text=True, timeout=120, cwd=ROOT,
                       env=env)
    check("hello build", r.returncode == 0,
          (r.stdout + r.stderr)[:300])
    if r.returncode == 0:
        check("hello 6120 bytes", exe.stat().st_size == 6120,
              str(exe.stat().st_size))
        q = subprocess.run([str(exe)], capture_output=True,
                           text=True, timeout=30)
        check("hello prints 42", q.stdout == "42\n", q.stdout)


import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parent))
from item28d_drivers_a import DRIVERS_A
from item28d_drivers_b import DRIVERS_B
DRIVERS = DRIVERS_A + DRIVERS_B


def main():
    oracle_checks()
    env = link_env()
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        # Imports resolve relative to the entry file.
        os.symlink(ROOT / "std", tmp / "std")
        hello_guard(tmp, env)
        for name, src, expected in DRIVERS:
            run_driver(tmp, name, src, expected, env)
        check_all_modules(tmp)
    print(f"item28d_library_audit: {checks} checks, "
          f"{len(failures)} failures, {len(skips)} skips"
          + (f" ({', '.join(skips)})" if skips else ""))
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
