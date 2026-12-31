#!/usr/bin/env python3
"""Item 20 child B: static WCET-style bound + stack bound (tools/wcet.py).

Black-box tests over the CLI.  Every exact cycle number below is
derived by hand from the documented cost model in tools/wcet.py
(literal/variable 1, + 1, * 3, call overhead 5, declaration 1,
return 2, if overhead 2, for setup 2 + bound expressions, for
iteration 3 + body, while check 2 + condition per check including
the final failing one, frame 16 + locals*8).  The model is an
ESTIMATE, not chip proof and not certification; these tests pin the
model's arithmetic and the BOUNDED/UNBOUNDED verdict logic, nothing
about real hardware timing.

Run from the work/ root:  python3 tests/item20_wcet.py
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WCET = ROOT / "tools" / "wcet.py"

checks = 0
failures = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    print(("PASS " if ok else "FAIL ") + name +
          ("" if ok else f"  [{detail}]"))
    if not ok:
        failures.append(name)


def run(src, *args):
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "prog.nx"
        path.write_text(src)
        p = subprocess.run([sys.executable, str(WCET), *args, str(path)],
                           capture_output=True, text=True)
    rep = None
    if "--json" in args and p.stdout.strip():
        try:
            rep = json.loads(p.stdout)
        except json.JSONDecodeError:
            rep = None
    return p.returncode, rep, p.stdout, p.stderr


def fn(rep, name):
    return next(f for f in rep["functions"] if f["name"] == name)


# ----------------------------------------------------------------------
# 1. Known small program: exact bound per the model.
#    add_one: return 2 + (x 1 + '+' 1 + 1) = 5.
#    toplevel: const decl 1+1=2, let decl 1+1=2,
#    for: setup 2 + range exprs (0,N)=2, 4 iters *
#         (iteration 3 + body total=total+add_one(i):
#          1+1+1+1 + call 5 + arg 1 + callee 5 = 15) = 4 + 4*18 = 76.
#    total = 2+2+76 = 80; exclusive (callee counted 0) = 60.
#    Stack: toplevel locals {N,total,i}=3 -> frame 16+24=40,
#    add_one locals {x}=1 -> frame 24; deepest chain 40+24 = 64.
#    80 cycles at the default 100 MHz = 0.8 us.
SMALL = """\
const N = 4;
function add_one(x: int): int { return x + 1; }
let total = 0;
for i in range(0, N) { total = total + add_one(i); }
"""
rc, rep, out, _ = run(SMALL, "--json")
check("small: exit 0 bounded", rc == 0 and rep["verdict"] == "BOUNDED",
      f"rc={rc} rep={rep and rep['verdict']}")
check("small: schema nix-wcet/1", rep["schema"] == "nix-wcet/1")
check("small: model labelled estimate, no certification claim",
      rep["model"]["kind"] == "estimate"
      and "not chip" in rep["model"]["disclaimer"]
      and "no certification" in rep["model"]["disclaimer"])
check("small: cost table emitted", rep["model"]["costs"]["call_overhead"] == 5
      and rep["model"]["slot_bytes"] == 8)
check("small: add_one cycles exact 5",
      fn(rep, "add_one")["cycles_inclusive"] == 5
      and fn(rep, "add_one")["cycles_exclusive"] == 5)
check("small: total exact 80, exclusive 60",
      rep["total_cycles"] == 80
      and fn(rep, "<toplevel>")["cycles_exclusive"] == 60,
      f"total={rep['total_cycles']}")
check("small: microseconds 0.8 at 100 MHz",
      rep["total_microseconds"] == 0.8 and rep["clock_mhz"] == 100.0)
check("small: stack exact 64 (frame 40 + callee 24)",
      rep["total_stack_bytes"] == 64
      and fn(rep, "<toplevel>")["frame_bytes"] == 40
      and fn(rep, "add_one")["frame_bytes"] == 24
      and fn(rep, "add_one")["stack_bytes"] == 24)
check("small: entry/all-bounded fields",
      rep["entry"] == "<toplevel>" and rep["all_functions_bounded"] is True
      and rep["reasons"] == [])

rc, rep16, _, _ = run(SMALL, "--json", "--clock-mhz", "16")
check("clock: 80 cycles at 16 MHz = 5.0 us",
      rc == 0 and rep16["total_microseconds"] == 5.0
      and rep16["total_cycles"] == 80)
rc, _, out, _ = run(SMALL)
check("text: labelled ESTIMATE, verdict and total shown",
      rc == 0 and "ESTIMATE, not chip proof, no certification" in out
      and "verdict: BOUNDED" in out and "cycles=80" in out)

# ----------------------------------------------------------------------
# 2. Nested loops multiply (not add).
#    inner: setup 2 + range 2 + 2*(3 + body s=s+1 =5) = 20.
#    outer: setup 2 + range 2 + 3*(3+20) = 73; + let 2 = 75.
#    Inner bound 2 -> 4: inner 4+4*8=36, outer 4+3*39=121, total 123.
#    (An additive model would give far smaller numbers.)
NESTED = """\
let s = 0;
for i in range(0, 3) { for j in range(0, 2) { s = s + 1; } }
"""
rc, rep, _, _ = run(NESTED, "--json")
check("nested loops: exact 75", rc == 0 and rep["total_cycles"] == 75,
      f"total={rep and rep['total_cycles']}")
rc, rep, _, _ = run(NESTED.replace("range(0, 2)", "range(0, 4)"), "--json")
check("nested loops: inner bound x2 multiplies to exact 123",
      rc == 0 and rep["total_cycles"] == 123,
      f"total={rep and rep['total_cycles']}")

# ----------------------------------------------------------------------
# 3. While counter pattern.
#    lets 2+2; condition i<5 costs 3, check overhead 2, 6 checks = 30;
#    body (s=s+i =5) + (i=i+1 =5) = 10, 5 iterations = 50; total 84.
WHILE = """\
let i = 0;
let s = 0;
while i < 5 { s = s + i; i = i + 1; }
"""
rc, rep, _, _ = run(WHILE, "--json")
check("while counter: exact 84", rc == 0 and rep["total_cycles"] == 84,
      f"total={rep and rep['total_cycles']}")
#    i<=10 step 3 from 0: values 0,3,6,9 -> 4 iterations, 5 checks.
#    lets 4; checks 5*(2+3)=25; body (s=s+1 =5)+(i+=3: 1+2+1=4)=9,
#    4*9=36; total 65.
rc, rep, _, _ = run("let i = 0;\nlet s = 0;\n"
                     "while i <= 10 { s = s + 1; i += 3; }\n", "--json")
check("while counter <= with step: exact 65",
      rc == 0 and rep["total_cycles"] == 65,
      f"total={rep and rep['total_cycles']}")
# const arithmetic + range step: const decl 1+(1+3+1)=6, let 2,
# for setup 2 + exprs 3 + 3 iters*(3 + body 5) = 29; total 37.
rc, rep, _, _ = run("const N = 2 * 3;\nlet s = 0;\n"
                     "for i in range(0, N, 2) { s = s + i; }\n", "--json")
check("for range const-arith bound + step: exact 37",
      rc == 0 and rep["total_cycles"] == 37,
      f"total={rep and rep['total_cycles']}")

# ----------------------------------------------------------------------
# 4. Unknown loop bound -> UNBOUNDED, never a number.
UNKNOWN_FOR = """\
function f(n: int): int {
    let s = 0;
    for i in range(0, n) { s = s + 1; }
    return s;
}
let x = f(3);
"""
rc, rep, _, _ = run(UNKNOWN_FOR, "--json")
f = fn(rep, "f")
check("unknown for bound: exit 1, UNBOUNDED",
      rc == 1 and rep["verdict"] == "UNBOUNDED"
      and f["verdict"] == "UNBOUNDED")
check("unknown for bound: cycle fields null, not numbers",
      rep["total_cycles"] is None and rep["total_microseconds"] is None
      and f["cycles_inclusive"] is None and f["cycles_exclusive"] is None
      and f["microseconds"] is None)
check("unknown for bound: located reason",
      any(r["kind"] == "unknown-loop" and r["line"] == 3
          for r in f["reasons"]),
      f"reasons={f['reasons']}")
check("unknown for bound: caller tainted with call-site reason",
      any(r["kind"] == "unbounded-callee" and r["line"] == 6
          for r in rep["reasons"]))
check("unknown for bound: stack still bounded (locals s,i + param)",
      f["stack_bytes"] == 16 + 3 * 8 and rep["total_stack_bytes"] == 64)
rc, _, out, _ = run(UNKNOWN_FOR)
check("unknown for bound: text says UNBOUNDED, no cycle number",
      rc == 1 and "cycles=UNBOUNDED" in out
      and "verdict: UNBOUNDED" in out)

rc, rep, _, _ = run("let i = 0;\nwhile true { i = i + 1; }\n", "--json")
check("while true: UNBOUNDED unknown-loop",
      rc == 1 and rep["verdict"] == "UNBOUNDED"
      and any(r["kind"] == "unknown-loop" for r in rep["reasons"]))
# data-dependent while (gcd shape): no counter proof
rc, rep, _, _ = run(
    "function gcd(a: int, b: int): int {\n"
    "    while b != 0 { const r = a % b; a = b; b = r; }\n"
    "    return a;\n}\n", "--json")
check("while data-dependent: UNBOUNDED, no entry total",
      rc == 1 and rep["entry"] is None and rep["total_cycles"] is None
      and fn(rep, "gcd")["verdict"] == "UNBOUNDED")
# continue may skip the counter step -> not proven
rc, rep, _, _ = run(
    "let i = 0;\nwhile i < 5 { if i == 2 { continue; } i = i + 1; }\n",
    "--json")
check("while continue skipping step: UNBOUNDED",
      rc == 1 and rep["verdict"] == "UNBOUNDED")
# zero-iteration loop: body never runs, does not taint.
# let 2 + for setup 2 + range exprs 2 = 6.
rc, rep, _, _ = run(
    "let s = 0;\nfor i in range(5, 5) { s = unknown_fn(s); }\n", "--json")
check("zero-iteration loop: BOUNDED exact 6",
      rc == 0 and rep["total_cycles"] == 6,
      f"rc={rc} total={rep and rep['total_cycles']}")

# ----------------------------------------------------------------------
# 5. Recursion (direct and mutual) -> cycles and stack UNBOUNDED.
RECURSION = """\
function fact(n: int): int {
    if n <= 1 { return 1; }
    return n * fact(n - 1);
}
function even(n: int): int { return odd(n); }
function odd(n: int): int { return even(n); }
let y = fact(5);
"""
rc, rep, _, _ = run(RECURSION, "--json")
check("recursion: exit 1 UNBOUNDED", rc == 1
      and rep["verdict"] == "UNBOUNDED" and rep["total_cycles"] is None)
for name in ("fact", "even", "odd"):
    g = fn(rep, name)
    check(f"recursion: {name} cycles+stack null with recursion reason",
          g["cycles_inclusive"] is None and g["stack_bytes"] is None
          and any(r["kind"] == "recursion" for r in g["reasons"]),
          f"{name}={g}")
check("recursion: mutual cycle path reported",
      any("even -> odd -> even" in r["message"]
          for r in fn(rep, "even")["reasons"]))
check("recursion: total stack null", rep["total_stack_bytes"] is None)

# ----------------------------------------------------------------------
# 6. Stack depth: deepest call chain, sequential calls take max.
#    c: locals {a,t}=2 frame 32, stack 32.  b: locals {a,u}=2 frame 32,
#    stack 32+32=64.  a2: locals {a}=1 frame 24, calls b then c
#    sequentially -> stack 24 + max(64,32) = 88 (not 24+64+32).
#    toplevel locals {z}=1 frame 24 -> total stack 24+88 = 112.
STACK = """\
function c(a: int): int { let t = a + 1; return t; }
function b(a: int): int { let u = c(a); return u; }
function a2(a: int): int { return b(a) + c(a); }
let z = a2(1);
"""
rc, rep, _, _ = run(STACK, "--json")
check("stack: frames 32/32/24",
      fn(rep, "c")["frame_bytes"] == 32
      and fn(rep, "b")["frame_bytes"] == 32
      and fn(rep, "a2")["frame_bytes"] == 24)
check("stack: deepest chain b->c, sequential max (a2=88, total=112)",
      fn(rep, "b")["stack_bytes"] == 64
      and fn(rep, "a2")["stack_bytes"] == 88
      and rep["total_stack_bytes"] == 112,
      f"a2={fn(rep, 'a2')['stack_bytes']} total={rep['total_stack_bytes']}")
check("stack: call graph reported",
      fn(rep, "a2")["calls"] == ["b", "c"])

# ----------------------------------------------------------------------
# 7. Branches take the max; unknown/extern calls are unbounded.
#    f: if overhead 2 + cond (x>0)=3 + max(return 2+x1+*3+lit1=7,
#    return 2+lit1=3) = 12.
rc, rep, _, _ = run(
    "function f(x: int): int {\n"
    "    if x > 0 { return x * 2; } else { return 1; }\n}\n"
    "let y = f(3);\n", "--json")
check("if: worst branch exact 12",
      rc == 0 and fn(rep, "f")["cycles_inclusive"] == 12)
rc, rep, _, _ = run("extern function ext(x: int): int;\nlet y = ext(1);\n",
                     "--json")
check("extern call: UNBOUNDED cycles+stack, external-call reason",
      rc == 1 and rep["total_cycles"] is None
      and rep["total_stack_bytes"] is None
      and any(r["kind"] == "external-call" for r in rep["reasons"]))
rc, rep, _, _ = run("let y = print(1);\n", "--json")
check("unknown call (print/IO): UNBOUNDED, unknown-call reason",
      rc == 1 and rep["verdict"] == "UNBOUNDED"
      and any(r["kind"] == "unknown-call" for r in rep["reasons"]))

# ----------------------------------------------------------------------
# 8. No top-level entry; errors.
rc, rep, _, _ = run("function f(x: int): int { return x + 1; }\n", "--json")
check("no entry: total null, verdict from functions, stack is max",
      rc == 0 and rep["entry"] is None and rep["total_cycles"] is None
      and rep["verdict"] == "BOUNDED" and rep["total_stack_bytes"] == 24)
rc, rep, _, err = run("function f(x: int): int { return x;\n", "--json")
check("parse error: exit 2", rc == 2 and rep is None, f"rc={rc} err={err}")
rc, _, _, _ = run(SMALL, "--json", "--clock-mhz", "0")
check("invalid clock: exit 2", rc == 2)
p = subprocess.run([sys.executable, str(WCET), "/nonexistent/nope.nx"],
                   capture_output=True, text=True)
check("missing file: exit 2", p.returncode == 2)

print(f"\n{checks - len(failures)}/{checks} checks passed")
if failures:
    print("FAILURES: " + ", ".join(failures))
    sys.exit(1)
