#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 15 group D matrix remainder rows: binfmt reader
(std/binfmt.nx ELF64 + PE32+), BLAS SIMD-friendly kernels
(std/blas.nx f64 *_fast/strided + f32 BlasArena32), f16
conversion library (std/f16.nx), i128/u128 checked library
types (std/int128.nx). All four rows stay partial (library
encodings/types, reader-only binfmt, no transpose/complex
BLAS); see evidence/item15-group-d.md.

Oracles are independent of the Nox code: Python struct 'e'
for f16 (overflow mapped to the infinity encoding, since
struct raises OverflowError where IEEE RNE gives infinity;
NaN payloads checked against the documented payload rule,
class/sign against struct), Python big integers for
int128, Python struct parsing plus readelf/objdump for
binfmt on system binaries and a byte-built synthetic PE32+
(no PE binary exists on this Linux host), and naive Python
loops / exact f32 simulation for BLAS. Programs are built
with ./nxc-self --audit-heap (0 live blocks asserted) from a
copied std subset in a temp dir, so concurrent edits to
other std modules cannot leak into a run. The BLAS
microbenchmark at the end is labelled micro and is not a
pass/fail gate; only its checksums are asserted.
"""
import math
import os
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
checks = 0
failures = []
diff_cases = {"f16": 0, "int128": 0, "binfmt": 0, "blas": 0}
STD_SUBSET = ["vector.nx", "option.nx", "outcome.nx",
              "string.nx", "blas.nx", "binfmt.nx", "binfmt_pe.nx",
              "f16.nx",
              "int128.nx", "nx/math.nx"]


def f32(v):
    try:
        return struct.unpack("<f", struct.pack("<f", v))[0]
    except OverflowError:
        return math.copysign(float("inf"), v)

def lit(v):
    if math.isnan(v): return "(0.0/0.0)"
    if math.isinf(v): return "(1.0/0.0)" if v > 0 else "(-1.0/0.0)"
    return repr(v)

def lit32(v):
    if math.isnan(v): return "(0.0f/0.0f)"
    if math.isinf(v): return "(1.0f/0.0f)" if v > 0 else "(-1.0f/0.0f)"
    return repr(f32(v)) + "f"


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")
        print(f"FAIL {name}: {detail}")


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


class Harness:
    def __init__(self, tmp):
        self.tmp = tmp
        for rel in STD_SUBSET:
            dst = tmp / "std" / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / "std" / rel, dst)

    def build(self, name, code):
        src = self.tmp / f"{name}.nx"
        exe = self.tmp / f"{name}.bin"
        src.write_text(code)
        r = subprocess.run(
            [str(ROOT / "nxc-self"), "build", str(src),
             "--audit-heap", "-O2", "-o", str(exe)],
            capture_output=True, text=True, timeout=600,
            cwd=self.tmp, env=build_env())
        check(f"{name} builds", r.returncode == 0,
              (r.stdout + r.stderr)[:1500])
        return exe if r.returncode == 0 else None

    def run(self, name, code, args=(), expect_rc=0,
            timeout=300):
        exe = self.build(name, code)
        if exe is None:
            return []
        q = subprocess.run([str(exe), *args],
                           capture_output=True, text=True,
                           timeout=timeout, cwd=self.tmp,
                           env=build_env())
        check(f"{name} rc={expect_rc}",
              q.returncode == expect_rc,
              f"rc={q.returncode} err={q.stderr[:400]!r} "
              f"out={q.stdout[:400]!r}")
        if expect_rc == 0:
            # Programs that link no heap runtime (pure f16)
            # print no audit line at all; when a line is
            # printed it must report 0 live.
            check(f"{name} heap audit 0 live",
                  q.stderr == ""
                  or "0 live blocks, 0 live bytes" in q.stderr,
                  q.stderr[:300])
        return q.stdout.splitlines()

    def run_exe(self, name, exe, args=()):
        q = subprocess.run([str(exe), *args],
                           capture_output=True, text=True,
                           timeout=300, cwd=self.tmp,
                           env=build_env())
        check(f"{name} rc=0", q.returncode == 0,
              f"rc={q.returncode} err={q.stderr[:400]!r} "
              f"out={q.stdout[:400]!r}")
        check(f"{name} heap audit 0 live",
              q.stderr == ""
              or "0 live blocks, 0 live bytes" in q.stderr,
              q.stderr[:300])
        return q.stdout.splitlines()

    def expect_lines_exe(self, name, exe, expected, args=()):
        got = self.run_exe(name, exe, args=args) \
            if exe is not None else []
        check(f"{name} trace ({len(expected)} lines)",
              got == expected,
              next((f"line {i}: got {g!r} want {w!r}"
                    for i, (g, w) in enumerate(
                        zip(got, expected)) if g != w),
                   f"length got {len(got)} "
                   f"want {len(expected)}"))
        return got

    def expect_lines(self, name, code, expected, args=()):
        got = self.run(name, code, args=args)
        check(f"{name} trace ({len(expected)} lines)",
              got == expected,
              next((f"line {i}: got {g!r} want {w!r}"
                    for i, (g, w) in enumerate(
                        zip(got, expected)) if g != w),
                   f"length got {len(got)} "
                   f"want {len(expected)}; tail got "
                   f"{got[len(expected):][:3]}"))
        return got



def hello_check(h):
    hello_src = h.tmp / "hello.nx"
    hello_exe = h.tmp / "hello.bin"
    hello_src.write_text('print("hello");\n')
    r = subprocess.run(
        [str(ROOT / "nxc-self"), "build", str(hello_src),
         "-O2", "-o", str(hello_exe)],
        capture_output=True, text=True, timeout=300,
        cwd=h.tmp, env=build_env())
    check("hello builds", r.returncode == 0,
          r.stdout + r.stderr)
    size = hello_exe.stat().st_size if hello_exe.exists() else -1
    check("hello size 6120 unchanged", size == 6120,
          f"size {size}")
    print(f"hello size: {size}")


def run_suite(name, sections):
    with tempfile.TemporaryDirectory(
            prefix=f"item15-{name}-") as td:
        h = Harness(Path(td))
        for label, fn in sections:
            fn(h)
            print(f"{label}: {diff_cases[label]} "
                  "differential cases")
        hello_check(h)
    total = sum(diff_cases[label] for label, _ in sections)
    print(f"item15_{name}: {checks} checks, "
          f"{len(failures)} failures, {total} "
          "differential cases")
    for failure in failures[:40]:
        print("FAIL", failure)
    return 1 if failures else 0
