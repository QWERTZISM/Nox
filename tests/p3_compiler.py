#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compiler check-mode IR-string skip (0.122 P3 tranche).

`nxc check` already returned after the validation pass, but that
pass built every LLVM instruction string (join/concat into the
monotonic text arena) only for line() to discard it. Hot lowering
helpers now gate construction on ir_off() (check_only && !writing)
in bootstrap/frontend_core.nx: jump/label/branch/guard, binary and
float lowering, load/store/allocate (including the allocations
accumulator and its ownership-layer appends), conversions/casts,
call argument/call text, definition/extern parameter and header
text, storage/record/table IR accumulators, print_operand, range
and switch comparisons, and debug-begin metadata. Operand names,
slots, type/ownership state and every reject() are unchanged:
builders that can reject (llvm, memory_address, cast_number,
widen) are still called and their results discarded. Direct
line(join(...)) sites outside those helpers (vector, closure,
literal, print-encoded and similar layers) still construct text
in check mode; that is the remaining limit of this tranche.

Diagnostics parity is the contract: for every invalid program
below, `check` and `ir` must agree on exit code and on the exact
diagnostic text (plain and --diag-json), and valid programs must
check clean with empty stdout, build, and run unchanged.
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


def measure_check(src):
    start = time.time()
    pid = os.fork()
    if pid == 0:
        fd = os.open(os.devnull, os.O_WRONLY)
        os.dup2(fd, 1)
        os.chdir(ROOT)
        os.execv(FRONTEND, ["nxc-self", "check", str(src)])
    _, status, usage = os.wait4(pid, 0)
    return (os.waitstatus_to_exitcode(status), time.time() - start,
            usage.ru_maxrss / 1024)


def run_mode(tmp, mode, src, extra=()):
    p = tmp / "t.nx"
    p.write_text(src)
    return subprocess.run([FRONTEND, mode, str(p), *extra],
                          capture_output=True, text=True, timeout=60,
                          cwd=ROOT)


VALID = [
    ("scalar arithmetic", """
function f(x:long long):long long {
    let a:long long=x*3+1; let b:long long=a/2; let c:long long=a%7;
    let d:long long=(a<<2)>>1; let e:long long=a&12|3^5;
    if a>b && c!=d { return a+b+c+d+e; }
    return 0;
}
print(f(10));
""", None),
    ("float and cast", """
function f(x:double):double { return x*1.5+0.25; }
let v:double=f(2.0);
print(v);
print((int)v);
print((long long)3.9);
""", None),
    ("string compare and text", """
let s:string=concat("ab","cd");
if s=="abcd" { print(s); }
print(substr(s,1,3));
print(len(s));
""", None),
    ("calls defer discard", """
function side(x:long long):void { print(x); }
function twice(x:long long):long long { return x*2; }
defer side(9);
side(twice(21));
print(twice(1));
""", None),
    ("range switch while", """
let total:long long=0;
for i in range(0,5) { total=total+i; }
switch total {
    case 10: { print(total); }
    default: { print(0); }
}
let n:long long=0;
while n<3 { n=n+1; }
print(n);
""", None),
    ("records and methods", """
class Point {
    public let x:long long;
    public let y:long long;
    public constructor(x:long long,y:long long) { self.x=x; self.y=y; }
    public function sum():long long { return self.x+self.y; }
}
let p=Point(20,22);
print(p.sum());
""", None),
    ("heap vector map", """
let v: int[] = vector(1);
push(v, 42);
let m = hashmap(8);
print(v[0]);
""", None),
    ("static and global", """
static let counter:long long=41;
global const limit:long long=100;
print(counter+1);
print(limit);
""", None),
    ("generic function", """
function ident<T>(x:T):T { return x; }
print(ident<long long>(42));
""", None),
    ("array literal", """
let a:int[3]=[10,20,12];
print(a[0]+a[2]);
""", None),
    ("enum", """
enum Color { Red, Green, Blue }
let c=Color.Green;
if c==Color.Green { print(42); }
""", None),
    ("print forms", """
print(true);
print(42);
print(1.5);
print("text");
print(1,2,3);
""", None),
]

INVALID = [
    ("type mismatch", "let x:long long=\"text\";\nprint(x);\n",
     "type mismatch"),
    ("unknown function", "print(nope(1));\n", "unknown function"),
    ("wrong argument count", """
function f(x:long long):long long { return x; }
print(f(1,2));
""", "too many arguments"),
    ("literal out of range", "let x:int=3000000000;\nprint(x);\n",
     "literal out of range"),
    ("negative unsigned", "let x:unsigned int=-1;\nprint(x);\n",
     "negative unsigned literal"),
    ("missing return", """
function f(x:long long):long long { let y:long long=x+1; }
print(f(1));
""", "missing return"),
    ("duplicate function", """
function f():long long { return 1; }
function f():long long { return 2; }
print(f());
""", "duplicate function"),
    ("duplicate variable", "let x:long long=1;\nlet x:long long=2;\nprint(x);\n",
     "duplicate variable"),
    ("bool ordered compare", "if true<false { print(1); }\n",
     "invalid operator for operand type"),
    ("bool arithmetic", "print(true+false);\n",
     "invalid operator for operand type"),
    ("syntax error", "let x:long long=;\n", "error"),
    ("unknown type", "let x:Nope=1;\nprint(x);\n", "error"),
    ("void as value", """
function f():void { print(1); }
print(f());
""", "void function used as a value"),
    ("return outside", "return 1;\n", "return outside function"),
]

RESULT_PRELUDE = """import "std/outcome.nx";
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
        # RSS/time on the generated many-function file. Bounds are
        # set from the measured post-tranche peaks with headroom
        # for shared-box variance, far under the pre-tranche check
        # peaks (300 functions 89 MiB, 600 functions 133 MiB).
        for functions, bound in ((300, 84), (600, 120)):
            src = tmp / f"many{functions}.nx"
            src.write_text(synthetic(functions))
            rc, wall, rss = measure_check(src)
            check(f"{functions}-function check compiles", rc == 0,
                  f"rc={rc}")
            check(f"{functions}-function check peak RSS bounded",
                  rss < bound, f"rss={rss:.1f}MiB wall={wall:.2f}s")
            print(f"p3_compiler: {functions} functions check "
                  f"{wall:.2f}s peak RSS {rss:.1f}MiB")

        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))

        # Valid: check clean + silent, ir clean, build + run.
        for name, src, _ in VALID:
            r = run_mode(tmp, "check", src)
            check(f"valid check: {name}",
                  r.returncode == 0 and r.stdout == "" and r.stderr == "",
                  f"rc={r.returncode} out={r.stdout[:200]!r} "
                  f"err={r.stderr[:200]!r}")
            r = run_mode(tmp, "check", src, ("-g",))
            check(f"valid check -g: {name}", r.returncode == 0,
                  f"rc={r.returncode} err={r.stderr[:200]!r}")
            r = run_mode(tmp, "check", src, ("--target", "aarch64"))
            check(f"valid check aarch64: {name}", r.returncode == 0,
                  f"rc={r.returncode} err={r.stderr[:200]!r}")

        # One build+run over the gated paths together.
        src = tmp / "run.nx"
        src.write_text("""
function twice(x:long long):long long { return x*2; }
let total:long long=0;
for i in range(0,5) { total=total+twice(i); }
print(total);
print(total/3);
print(total%7);
print(true);
print("done");
""")
        exe = tmp / "runbin"
        r = subprocess.run([FRONTEND, "build", str(src), "-O2",
                            "-o", str(exe)], capture_output=True,
                           text=True, timeout=60, cwd=ROOT)
        check("build gated paths", r.returncode == 0,
              f"rc={r.returncode} err={r.stderr[:200]!r}")
        if r.returncode == 0:
            q = subprocess.run([str(exe)], capture_output=True,
                               text=True, timeout=30)
            check("run gated paths",
                  q.returncode == 0 and
                  q.stdout == "20\n6\n6\ntrue\ndone\n",
                  f"rc={q.returncode} out={q.stdout!r}")

        # Invalid: check and ir diagnostics identical, exact text.
        for name, src, needle in INVALID:
            c = run_mode(tmp, "check", src)
            i = run_mode(tmp, "ir", src)
            check(f"invalid rejected: {name}",
                  c.returncode != 0 and needle in (c.stdout + c.stderr),
                  f"rc={c.returncode} out={(c.stdout + c.stderr)[:300]!r}")
            check(f"invalid check==ir: {name}",
                  c.returncode == i.returncode and
                  c.stdout == i.stdout and c.stderr == i.stderr,
                  f"check rc={c.returncode} out={c.stdout[:200]!r} "
                  f"err={c.stderr[:200]!r}; ir rc={i.returncode} "
                  f"out={i.stdout[:200]!r} err={i.stderr[:200]!r}")
            cj = run_mode(tmp, "check", src, ("--diag-json",))
            ij = run_mode(tmp, "ir", src, ("--diag-json",))
            check(f"invalid diag-json check==ir: {name}",
                  cj.returncode == ij.returncode and
                  cj.stdout == ij.stdout and cj.stderr == ij.stderr,
                  f"check rc={cj.returncode} out={cj.stdout[:200]!r}; "
                  f"ir rc={ij.returncode} out={ij.stdout[:200]!r}")

        # Must-use Result stays enforced in check mode exactly.
        c = run_mode(tmp, "check", RESULT_PRELUDE + """
let r=fallible();
r=okval();
print(r.unwrap());
""")
        check("must-use unchecked overwrite in check",
              c.returncode != 0 and
              "binding `r` is overwritten before it is checked"
              in (c.stdout + c.stderr),
              f"rc={c.returncode} out={(c.stdout + c.stderr)[:300]!r}")
        c = run_mode(tmp, "check", RESULT_PRELUDE + """
let r=fallible();
print(r.unwrap_err());
r=okval();
print(r.unwrap());
""")
        check("must-use checked overwrite in check",
              c.returncode == 0 and c.stdout == "",
              f"rc={c.returncode} out={(c.stdout + c.stderr)[:300]!r}")

        # Freestanding print reject survives the print_operand gate.
        c = run_mode(tmp, "check", "print(1);\n", ("--freestanding",))
        i = run_mode(tmp, "ir", "print(1);\n", ("--freestanding",))
        check("freestanding print check==ir",
              c.returncode != 0 and c.returncode == i.returncode and
              c.stdout == i.stdout and c.stderr == i.stderr,
              f"check rc={c.returncode} out={c.stdout[:200]!r}; "
              f"ir rc={i.returncode} out={i.stdout[:200]!r}")

    print(f"p3_compiler: {checks} checks, {len(failures)} failures")
    for failure in failures:
        print("FAIL", failure)
    raise SystemExit(1 if failures else 0)


if __name__ == "__main__":
    main()
