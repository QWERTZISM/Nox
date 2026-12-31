#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compiler retained-arena + must-use overwrite (0.122 P2 tranche D).

Arena: 300/600/1200 functions with 30 checked operations each
(9,000/18,000/36,000 panic sites). Panic site keys used to
hex-encode reason|file|row|col|func char by char into the
monotonic text arena, and site/block records accumulated by
whole-string tail append; the 1200-function IR compile peaked
at 966 MiB. Numeric site keys over interned indices, a
4-entry intern memo, binary-counter segmented record
builders (sb_* in bootstrap/tables_b.nx), a binding-entry
cache and smaller segment tails keep retained copies
near-linear with byte-identical IR (site count pinned).
Bounds are generous for shared-box contention but far under
the pre-tranche peaks.

Must-use overwrite (SEMANTICS S6.24): plain assignment to a
Result binding used to hit the generic move-only resource
reject, checked or not. Now overwriting a live unchecked
Result is a must-use compile error naming the binding;
overwriting after a reference/check/transfer is legal and
the new value is tracked unchecked again. _-prefixed names
overwrite freely (explicit discard). Field/element/capture
assignment stays move-only. Frontend-only: the C seed has
no Result (S9).
"""
import os
import shutil
import subprocess
import tempfile
import time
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


def synthetic(functions):
    out = []
    for i in range(functions):
        out.append(f"function f{i}(x:long long):long long {{")
        out.append("let s:long long=x;")
        for j in range(10):
            out.append(
                f"let a{j}:long long=s+{j + 1}; s=s+a{j}; "
                f"if s>{1000 + j} {{ s=s-{j + 1}; }}")
        out.append("return s; }")
    out.append("print(f0(1));")
    return "\n".join(out) + "\n"


def measure_ir(src, out_path):
    start = time.time()
    pid = os.fork()
    if pid == 0:
        fd = os.open(out_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
        os.dup2(fd, 1)
        os.chdir(ROOT)
        os.execv(FRONTEND, ["nxc-self", "ir", str(src)])
    _, status, usage = os.wait4(pid, 0)
    return (os.waitstatus_to_exitcode(status), time.time() - start,
            usage.ru_maxrss / 1024)


def build(tmp, src):
    p = tmp / "t.nx"
    p.write_text(src)
    exe = tmp / "tbin"
    if exe.exists():
        exe.unlink()
    r = subprocess.run([FRONTEND, "build", str(p), "-O2", "-o", str(exe)],
                       capture_output=True, text=True, timeout=60, cwd=ROOT)
    return r, exe


def expect(tmp, name, src, stdout):
    r, exe = build(tmp, src)
    if r.returncode != 0:
        check(name, False, f"build rejected: {(r.stdout + r.stderr)[:300]}")
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
    check(name, q.returncode == 0 and q.stdout == stdout,
          f"rc={q.returncode} out={q.stdout!r} err={q.stderr[:200]!r} "
          f"want {stdout!r}")


def expect_reject(tmp, name, src, needle="overwritten before it is checked"):
    r, _ = build(tmp, src)
    check(name, r.returncode != 0 and needle in (r.stdout + r.stderr),
          f"rc={r.returncode} out={(r.stdout + r.stderr)[:300]!r}")


PRELUDE = """import "std/outcome.nx";
function fallible():Result<long long,int> {
    return Result<long long,int>.err(7);
}
function okval():Result<long long,int> {
    return Result<long long,int>.ok(42);
}
"""


def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        # Retained arena: RSS bounds + unchanged site count.
        for functions, bound in ((300, 200), (600, 340), (1200, 620)):
            src = tmp / f"many{functions}.nx"
            src.write_text(synthetic(functions))
            ir = tmp / f"many{functions}.ll"
            rc, wall, rss = measure_ir(src, ir)
            text = ir.read_text() if ir.exists() else ""
            sites = text.count("\n@nix.panic.site")
            check(f"{functions}-function IR compiles", rc == 0, f"rc={rc}")
            check(f"{functions}-function panic site count unchanged",
                  sites == functions * 30, f"sites={sites}")
            check(f"{functions}-function IR peak RSS bounded",
                  rss < bound, f"rss={rss:.1f}MiB wall={wall:.2f}s")
            print(f"p2_compiler: {functions} functions IR {wall:.2f}s "
                  f"peak RSS {rss:.1f}MiB sites={sites}")

        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))

        # Unchecked overwrite: must-use error naming the binding.
        expect_reject(tmp, "unchecked overwrite", PRELUDE + """
let r=fallible();
r=okval();
print(r.unwrap());
""", needle="binding `r` is overwritten before it is checked")
        expect_reject(tmp, "unchecked parameter overwrite", PRELUDE + """
function sink(r:Result<long long,int>):void {
    r=okval();
    print(r.unwrap());
}
sink(fallible());
""")
        expect_reject(tmp, "second overwrite unchecked", PRELUDE + """
let r=fallible();
print(r.unwrap_err());
r=fallible();
r=okval();
print(r.unwrap());
""")
        expect_reject(tmp, "overwrite in loop unchecked", PRELUDE + """
let r=fallible();
for i in range(0,2) { r=okval(); }
print(r.unwrap());
""")
        expect_reject(tmp, "overwrite in arm unchecked", PRELUDE + """
let r=fallible();
if true { r=okval(); }
print(r.unwrap());
""")
        expect_reject(tmp, "move dest overwrite unchecked", PRELUDE + """
let r=fallible();
let q=move r;
q=okval();
print(q.unwrap());
""", needle="binding `q` is overwritten before it is checked")
        # Legal overwrite, then the new value is tracked again.
        expect_reject(tmp, "new value unused after overwrite", PRELUDE + """
let r=fallible();
print(r.unwrap_err());
r=okval();
print(1);
""", needle="binding `r` is never used")
        # Field assignment stays move-only (no unchecked overwrite).
        expect_reject(tmp, "field overwrite move-only", PRELUDE + """
class Holder {
    public let r:Result<long long,int>;
    public constructor() {self.r=fallible();}
}
let h=Holder();
h.r=okval();
print(h.r.unwrap());
""", needle="resource is move-only")

        # Checked overwrite is legal; new value checked after.
        expect(tmp, "checked overwrite", PRELUDE + """
let r=fallible();
print(r.unwrap_err());
r=okval();
print(r.unwrap());
""", "7\n42\n")
        expect(tmp, "is_ok check then overwrite", PRELUDE + """
let r=fallible();
if r.is_err() { print(7); }
r=okval();
print(r.unwrap());
""", "7\n42\n")
        expect(tmp, "retry loop overwrite", PRELUDE + """
let r=fallible();
while r.is_err() { r=okval(); }
print(r.unwrap());
""", "42\n")
        expect(tmp, "underscore overwrite unchecked", PRELUDE + """
let _r=fallible();
_r=okval();
print(_r.unwrap());
""", "42\n")
        expect(tmp, "RHS transfer then overwrite", PRELUDE + """
function sink(x:Result<long long,int>):Result<long long,int> {
    print(x.unwrap_err());
    return okval();
}
let r=fallible();
r=sink(move r);
print(r.unwrap());
""", "7\n42\n")
        expect(tmp, "conditional check then overwrite", PRELUDE + """
let r=fallible();
if false { print(r.unwrap_err()); }
r=okval();
print(r.unwrap());
""", "42\n")
        expect(tmp, "checked move dest overwrite", PRELUDE + """
let r=fallible();
let q=move r;
print(q.unwrap_err());
q=okval();
print(q.unwrap());
""", "7\n42\n")
        expect(tmp, "overwrite outer in block checked", PRELUDE + """
let r=fallible();
print(r.unwrap_err());
if true { r=okval(); }
print(r.unwrap());
""", "7\n42\n")
        expect(tmp, "generic parameter checked overwrite", PRELUDE + """
function sink<T>(r:Result<T,int>,v:T):void {
    print(r.unwrap_err());
    r=Result<T,int>.ok(v);
    print(r.unwrap());
}
sink<long long>(fallible(),42);
""", "7\n42\n")

    print(f"p2_compiler: {checks} checks, {len(failures)} failures")
    for failure in failures:
        print("FAIL", failure)
    raise SystemExit(1 if failures else 0)


if __name__ == "__main__":
    main()
