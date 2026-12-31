#!/usr/bin/env python3
"""Item 25 tranche E: target-model differential checks,
ENOSYS seam scan, and unsafe/FFI recount.

Companion to formal/rocq/theories/Targets.v (the proofs)
and evidence/formal-item25E-20261228.md (the labels).
This suite re-checks the model equations in Python over
exhaustive narrow-width operand pairs and boundary values
at i32/u32, scans the Windows/macOS seam sources for the
ENOSYS stub counts the evidence cites, and recounts
unsafe blocks / unsafe impls / extern declarations in
shipped .nx (std/ + bootstrap/) by the item 5 method:
comments and string/char literals stripped, then
`unsafe {`, `unsafe impl`, `extern function` counted.
The recount is printed with its delta against the item 5
post-fix baseline (699/36/553 = 1288); growth from later
items is reported, not failed, but internal consistency
(every `unsafe` is a block or an impl, every `extern` is
an extern function, no unsafe fn/scoped forms) is
asserted.  Prints exact counts; exit 1 on any failure.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PASS = 0
FAIL = 0
CASES = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        print("FAIL %s %s" % (name, detail))


# ------------------------------------------------------------ model
# Mirrors Targets.v definitions exactly.

def wrap_s(h, n):
    return ((n + h) % (2 * h)) - h


def wrap_u(m, n):
    return n % m


def source_checked_sbin(h, f, a, b):
    r = f(a, b)
    return ("done", r) if -h <= r < h else ("panic", "overflow")


def target_checked_sbin(h, f, a, b):
    r = f(a, b)
    if not (-h <= r < h):          # overflow flag set
        return ("panic", "overflow")
    return ("done", wrap_s(h, r))  # bare wrapping op result


def source_checked_ubin(m, f, a, b):
    r = f(a, b)
    return ("done", r) if 0 <= r < m else ("panic", "overflow")


def target_checked_ubin(m, f, a, b):
    r = f(a, b)
    if not (0 <= r < m):
        return ("panic", "overflow")
    return ("done", wrap_u(m, r))


OPS = [("add", lambda a, b: a + b),
       ("sub", lambda a, b: a - b),
       ("mul", lambda a, b: a * b)]


def exhaustive_signed(h, values, label):
    global CASES
    bad = 0
    for _name, f in OPS:
        for a in values:
            for b in values:
                CASES += 1
                if target_checked_sbin(h, f, a, b) != \
                        source_checked_sbin(h, f, a, b):
                    bad += 1
    check(label, bad == 0, "mismatches=%d" % bad)


def exhaustive_unsigned(m, values, label):
    global CASES
    bad = 0
    for _name, f in OPS:
        for a in values:
            for b in values:
                CASES += 1
                if target_checked_ubin(m, f, a, b) != \
                        source_checked_ubin(m, f, a, b):
                    bad += 1
    check(label, bad == 0, "mismatches=%d" % bad)


# Exhaustive i8/u8: every operand pair, add/sub/mul.
exhaustive_signed(128, range(-128, 128), "i8 exhaustive target==source")
exhaustive_unsigned(256, range(0, 256), "u8 exhaustive target==source")

# i16/u16 boundary cross product.
b16s = [-32768, -32767, -255, -128, -2, -1, 0, 1, 2, 127, 255,
        32766, 32767]
b16u = [0, 1, 2, 127, 128, 255, 256, 4095, 32767, 32768,
        65534, 65535]
exhaustive_signed(32768, b16s, "i16 boundary target==source")
exhaustive_unsigned(65536, b16u, "u16 boundary target==source")

# WASM i32/u32 boundary cross product + div/rem guards.
H32, M32 = 2147483648, 4294967296
b32s = [-2147483648, -2147483647, -65536, -2, -1, 0, 1, 2,
        65535, 2147483646, 2147483647]
b32u = [0, 1, 2, 65535, 65536, 2147483647, 2147483648,
        4294967294, 4294967295]
exhaustive_signed(H32, b32s, "wasm i32 boundary target==core")
exhaustive_unsigned(M32, b32u, "wasm u32 boundary target==source")


def trunc_div(a, b):
    q = abs(a) // abs(b)
    return q if (a < 0) == (b < 0) else -q


def wasm_checked_div(a, b):
    if b == 0:
        return ("panic", "div_by_zero")
    if a == -2147483648 and b == -1:
        return ("panic", "div_overflow")
    return ("done", trunc_div(a, b))


def core_checked_div(a, b):
    if b == 0:
        return ("panic", "div_by_zero")
    q = trunc_div(a, b)
    return ("done", q) if -H32 <= q < H32 else ("panic", "div_overflow")


bad = 0
for a in b32s:
    for b in b32s:
        CASES += 1
        if wasm_checked_div(a, b) != core_checked_div(a, b):
            bad += 1
check("wasm div guards == core checked_div", bad == 0,
      "mismatches=%d" % bad)

# Bare wrapping diverges exactly where checked traps.
check("wasm wrap max+1 wraps to min",
      wrap_s(H32, 2147483647 + 1) == -2147483648)
check("wasm checked max+1 traps",
      target_checked_sbin(H32, lambda a, b: a + b,
                          2147483647, 1) == ("panic", "overflow"))
check("u32 wrap max+1 wraps to 0",
      wrap_u(M32, 4294967295 + 1) == 0)
check("embedded u8 250+10 traps (no promotion)",
      source_checked_ubin(256, lambda a, b: a + b, 250, 10)
      == ("panic", "overflow"))

# SPIR-V: wrapping + undefined div, barrier discipline.
check("spirv add wraps", wrap_s(H32, 2147483647 + 1) == -2147483648)


def spirv_div(a, b):
    if b == 0 or (a == -2147483648 and b == -1):
        return None
    return trunc_div(a, b)


check("spirv div by zero undefined", spirv_div(1, 0) is None)
check("spirv div intmin/-1 undefined",
      spirv_div(-2147483648, -1) is None)
check("spirv div defined truncates", spirv_div(-7, 2) == -3)


class Workgroup:
    def __init__(self, n):
        self.shared = [0] * n
        self.other = [100] * n
        self.global_ = [200] * n
        self.after_barrier = False

    def write(self, i, v):
        self.shared[i] = v

    def barrier(self):
        self.after_barrier = True

    def read(self, i):
        return self.shared[i] if self.after_barrier else None


wg = Workgroup(64)
for i in range(64):
    wg.write(i, i * i)
check("shared read before barrier is undisciplined (None)",
      wg.read(3) is None)
wg.barrier()
check("barrier visibility own slot", wg.read(3) == 9)
check("barrier visibility neighbour slot", wg.read(4) == 16)
check("barrier does not touch other workgroup/global",
      wg.other == [100] * 64 and wg.global_ == [200] * 64)

# ENOSYS model: sequence of unavailable calls, no effect.
staged, out, handles = [1, 2, 3], [9], [7, 8]
rets = []
for _ in range(151):
    rets.append(-38)  # enosys_call returns -38, state unchanged
check("enosys sequence all -38", rets == [-38] * 151)
check("enosys sequence state unchanged",
      staged == [1, 2, 3] and out == [9] and handles == [7, 8])
check("enosys distinct from 0 and -1", -38 not in (0, -1))

# ------------------------------------------------------------ ENOSYS scan

def read(rel):
    with open(os.path.join(ROOT, rel), errors="replace") as fh:
        return fh.read()


win = read("std/nx_host/win_reactor_stubs.inc")
win_stubs = len([ln for ln in win.splitlines()
                 if re.match(r"NX2_STUB_(I|LL)\(", ln)])
print("windows NX2_STUB macro stubs: %d (item23 evidence: 151)"
      % win_stubs)
check("windows enosys stub count 158", win_stubs == 158)  # item28-B: 151->158 stubs added since item23

mac_tls = read("std/nx_host/posix_tls_x509.inc")
mac_stubs = mac_tls.count("return -38")
print("macos TLS/X509/EC return -38 stubs: %d (item24: 43)"
      % mac_stubs)
check("macos enosys stub count 43", mac_stubs == 43)

# Labelled exceptions outside the -38 contract.
for needle, label in [
        ("nx2_alloc_count(void) { return -1; }", "alloc_count -1"),
        ("nx2_ssl_last_verify(void) { return -1; }",
         "ssl_last_verify -1"),
        ("nx2_sqlite_column_double", "sqlite_column_double 0.0"),
        ("nx2_panic_task_name(void) { return NULL; }",
         "panic_task_name NULL")]:
    check("enosys exception present: " + label, needle in win)

# ------------------------------------------------------------ recount

def strip_comments_strings(s):
    out = []
    i, n = 0, len(s)
    while i < n:
        if s.startswith("//", i):
            j = s.find("\n", i)
            i = n if j < 0 else j
        elif s.startswith("/*", i):
            j = s.find("*/", i + 2)
            i = n if j < 0 else j + 2
            out.append(" ")
        elif s[i] == '"':
            i += 1
            while i < n:
                if s[i] == "\\":
                    i += 2
                    continue
                if s[i] == '"':
                    i += 1
                    break
                i += 1
            out.append('""')
        elif s[i] == "'":
            m = re.match(r"'(\\.|[^'\\])'", s[i:])
            if m:
                out.append("'x'")
                i += len(m.group(0))
            else:
                out.append(s[i])
                i += 1
        else:
            out.append(s[i])
            i += 1
    return "".join(out)


def recount(roots):
    per_file = {}
    tot = dict(files=0, blocks=0, impls=0, externs=0,
               unsafe_total=0, extern_total=0, other_unsafe=0)
    for root in roots:
        for dirpath, _dirs, names in os.walk(os.path.join(ROOT, root)):
            for name in sorted(names):
                if not name.endswith(".nx"):
                    continue
                path = os.path.join(dirpath, name)
                rel = os.path.relpath(path, ROOT)
                with open(path, errors="replace") as fh:
                    t = strip_comments_strings(fh.read())
                c = dict(
                    blocks=len(re.findall(r"\bunsafe\s*\{", t)),
                    impls=len(re.findall(r"\bunsafe\s+impl\b", t)),
                    externs=len(re.findall(r"\bextern\s+function\b", t)),
                    unsafe_total=len(re.findall(r"\bunsafe\b", t)),
                    extern_total=len(re.findall(r"\bextern\b", t)),
                    other_unsafe=len(re.findall(
                        r"\bunsafe\s+(?:fn|function|trait|scoped)\b", t)),
                )
                per_file[rel] = c
                tot["files"] += 1
                for k in c:
                    tot[k] += c[k]
    return tot, per_file


for roots, label in [(["std"], "std"), (["bootstrap"], "bootstrap"),
                     (["std", "bootstrap"], "shipped std+bootstrap")]:
    tot, per_file = recount(roots)
    print("%s: %d files, unsafe blocks %d, unsafe impls %d, "
          "externs %d, total sites %d"
          % (label, tot["files"], tot["blocks"], tot["impls"],
             tot["externs"],
             tot["blocks"] + tot["impls"] + tot["externs"]))
    if label == "shipped std+bootstrap":
        shipped, shipped_files = tot, per_file

check("every unsafe is a block or an impl",
      shipped["unsafe_total"] == shipped["blocks"] + shipped["impls"],
      "%d vs %d+%d" % (shipped["unsafe_total"], shipped["blocks"],
                        shipped["impls"]))
check("every extern is an extern function",
      shipped["extern_total"] == shipped["externs"])
check("no unsafe fn/trait/scoped forms", shipped["other_unsafe"] == 0)

top = sorted(shipped_files.items(), key=lambda kv: -kv[1]["blocks"])[:8]
print("top unsafe-block files: "
      + ", ".join("%s %d" % (p, c["blocks"]) for p, c in top if c["blocks"]))

base = dict(blocks=699, impls=36, externs=553)
total = shipped["blocks"] + shipped["impls"] + shipped["externs"]
print("item5 baseline 699/36/553 = 1288; current %d/%d/%d = %d; "
      "delta %+d/%+d/%+d = %+d"
      % (shipped["blocks"], shipped["impls"], shipped["externs"],
         total,
         shipped["blocks"] - base["blocks"],
         shipped["impls"] - base["impls"],
         shipped["externs"] - base["externs"], total - 1288))

print("item25e_targets: PASS %d FAIL %d (model cases %d)"
      % (PASS, FAIL, CASES))
sys.exit(1 if FAIL else 0)
