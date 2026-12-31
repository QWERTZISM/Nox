#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 20 child A: safety-profile checker (tools/safety_profile.py).

Standalone: python3 tests/item20_safety.py
Covers a clean program passing --strict, each rule's violation
located (SP001 explicit panic, SP002 unproven/definite panic
sites default-vs-strict, SP003 allocation, SP004 unbounded loop,
SP005 direct+mutual recursion with overload non-recursion,
SP006 unsafe inventory default-vs---forbid-unsafe), bounded-loop
bound/iteration reporting, JSON schema nix-safety/1 with exact
counts, text format, multi-file call graph, comments/strings not
triggering, and CLI exit codes 0/1/2.  No syntax change and no
certification claim is involved.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from safety_profile import analyze_sources, analyze_text  # noqa: E402

checks = 0
failures = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")


def by_rule(report, rule):
    return [f for f in report["findings"] if f["rule"] == rule]


def run_cli(args, files):
    """files: {name: text}; returns (exit, stdout, stderr)."""
    with tempfile.TemporaryDirectory() as td:
        paths = []
        for name, text in files.items():
            p = Path(td) / name
            p.write_text(text)
            paths.append(str(p))
        proc = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "safety_profile.py")]
            + args + paths,
            capture_output=True, text=True)
        return proc.returncode, proc.stdout, proc.stderr


# ---------------------------------------------------------- clean
CLEAN = """\
const LIMIT: int = 4;
function total(): int {
    let a = [10, 20, 30];
    let s = 0;
    for i in range(0, LIMIT) {
        s = wrapping_add(s, a[1]);
    }
    return wrapping_add(s, 12 / 3);
}
function count(): int {
    let i = 0;
    let s = 0;
    while i < 3 {
        s = wrapping_add(s, 1);
        i = wrapping_add(i, 1);
    }
    return s;
}
"""
r = analyze_text(CLEAN, "clean.nx", strict=True)
check("clean strict ok", r["ok"] and r["findings"] == [],
      str(r["findings"]))
check("clean summary exact", r["summary"] == {
    "files": 1, "functions": 2, "violations": 0, "warnings": 0,
    "info": 0, "panic_sites": 2, "explicit_panics": 0,
    "panic_proven": 2, "panic_unproven": 0, "allocations": 0,
    "loops": 2, "bounded_loops": 2, "unbounded_loops": 0,
    "recursive_functions": 0, "unsafe_blocks": 0, "externs": 0,
    "unsafe_total": 0}, str(r["summary"]))
check("clean loop bounds reported",
      [(x["kind"], x["bound"], x["iterations"]) for x in r["loops"]]
      == [("for", 4, 4), ("while", 3, 3)], str(r["loops"]))
check("clean panic sites proven kinds",
      [(x["kind"], x["classification"]) for x in r["panic_sites"]]
      == [("index", "proven"), ("division", "proven")],
      str(r["panic_sites"]))
code, out, _ = run_cli(["--strict"], {"clean.nx": CLEAN})
check("clean CLI exit 0", code == 0 and "safety: OK" in out,
      f"{code} {out}")
code, out, _ = run_cli(["--json", "--strict"], {"clean.nx": CLEAN})
parsed = json.loads(out)
check("clean JSON schema+ok", code == 0
      and parsed["schema"] == "nix-safety/1" and parsed["ok"]
      and parsed["strict"] and not parsed["forbid_unsafe"],
      out[:200])

# ------------------------------------------------- SP001 explicit
src = """\
function a(): void { panic("boom"); }
function b(x: int): void { assert(x > 0, "pos"); }
function c(): void { unreachable(); }
function d(): void { todo("later"); }
"""
r = analyze_text(src, "p.nx")
hits = by_rule(r, "SP001")
check("explicit panic count", len(hits) == 4
      and r["summary"]["explicit_panics"] == 4
      and r["summary"]["violations"] == 4 and not r["ok"],
      str(r["summary"]))
check("explicit panic located",
      [(h["line"], h["col"], h["function"]) for h in hits]
      == [(1, 22, "a"), (2, 28, "b"), (3, 22, "c"), (4, 22, "d")],
      str(hits))
code, out, _ = run_cli([], {"p.nx": src})
check("explicit CLI exit 1 + located text", code == 1
      and re.search(r"p\.nx:1:22: error SP001 explicit-panic:",
                    out) is not None, f"{code} {out}")

# --------------------------------------- SP002 unproven / strict
src = ("function f(a: int, b: int, xs: Vector<int>): int {\n"
       "    return a / b + xs[a];\n"
       "}\n")
r = analyze_text(src, "u.nx")
check("unproven sites are warnings by default",
      r["ok"] and r["summary"]["panic_unproven"] == 3
      and r["summary"]["warnings"] == 3
      and r["summary"]["violations"] == 0, str(r["summary"]))
check("unproven kinds exact",
      sorted(x["kind"] for x in r["panic_sites"])
      == ["checked-arith", "division", "index"],
      str(r["panic_sites"]))
r = analyze_text(src, "u.nx", strict=True)
check("unproven sites fail strict",
      not r["ok"] and r["summary"]["violations"] == 3
      and all(f["severity"] == "error"
              for f in by_rule(r, "SP002")), str(r["findings"]))
code, _, _ = run_cli([], {"u.nx": src})
check("unproven default CLI exit 0", code == 0, str(code))
code, _, _ = run_cli(["--strict"], {"u.nx": src})
check("unproven strict CLI exit 1", code == 1, str(code))

# definite panic sites fail in both modes
src = ("function f(a: int): int { return a / 0; }\n"
       "function g(): int { let xs = [1, 2]; return xs[5]; }\n"
       "function h(o: Option<int>): int { return o.unwrap(); }\n")
r = analyze_text(src, "d.nx")
check("definite div0 + OOB are errors by default",
      r["summary"]["violations"] == 2
      and r["summary"]["warnings"] == 1  # unwrap
      and sum(1 for x in r["panic_sites"] if x["definite"]) == 2,
      str(r["summary"]) + str(r["panic_sites"]))
r = analyze_text(src, "d.nx", strict=True)
check("unwrap also fails strict",
      r["summary"]["violations"] == 3, str(r["summary"]))

# proven classification breadth: const divisor, identity, >> lit
src = ("const D: int = 7;\n"
       "function f(a: int): int {\n"
       "    return wrapping_add(a / D, a + 0) + (a >> 2);\n"
       "}\n")
r = analyze_text(src, "pr.nx", strict=True)
# sites: a/D proven, a+0 proven, >>2 proven, outer + unproven
check("proven classification narrow",
      r["summary"]["panic_proven"] == 3
      and r["summary"]["panic_unproven"] == 1, str(r["panic_sites"]))

# --------------------------------------------------- SP003 alloc
src = """\
function f(x: int): int {
    let v = Vector<int>();
    v.push(1);
    append(v, 2);
    let s = String.from("ada");
    let m = HashMap<string, int>();
    let p = alloc(16);
    let b = box(1);
    let t = format("{}", x);
    let u = f"hi {x}";
    let g = closure [copy x: int] (y: int): int {
        return wrapping_add(x, y);
    };
    return x;
}
"""
r = analyze_text(src, "a.nx")
hits = by_rule(r, "SP003")
check("allocation count exact", len(hits) == 10
      and r["summary"]["allocations"] == 10
      and r["summary"]["violations"] == 10, str(hits))
check("allocation kinds exact",
      [h["detail"]["kind"] for h in hits]
      == ["constructor", "push", "append", "constructor",
          "constructor", "alloc", "box", "format",
          "interpolation", "closure-capture"], str(hits))
check("allocation located lines",
      [h["line"] for h in hits]
      == [2, 3, 4, 5, 6, 7, 8, 9, 10, 11], str(hits))
# type annotations and non-capturing closure do not allocate
src = ("function f(v: Vector<int>, s: String): int {\n"
       "    let g = closure (y: int): int { return y; };\n"
       "    return 1;\n"
       "}\n")
r = analyze_text(src, "a2.nx")
check("annotation + captureless closure no alloc",
      r["summary"]["allocations"] == 0, str(r["findings"]))

# ---------------------------------------------------- SP004 loops
src = """\
const N: int = 9;
function f(xs: Vector<int>, n: int): int {
    let s = 0;
    for i in range(0, N) { s = wrapping_add(s, i); }
    for x in xs { s = wrapping_add(s, x); }
    while true { break; }
    let i = 0;
    while i < n { i = wrapping_add(i, 1); }
    let j = 3;
    while j > 0 { j = wrapping_sub(j, 1); }
    return s;
}
"""
r = analyze_text(src, "l.nx")
check("loop counts exact",
      r["summary"]["loops"] == 5
      and r["summary"]["bounded_loops"] == 2
      and r["summary"]["unbounded_loops"] == 3
      and len(by_rule(r, "SP004")) == 3, str(r["summary"]))
check("loop bounds exact",
      [(x["kind"], x["bounded"], x["bound"], x["iterations"])
       for x in r["loops"]]
      == [("for", True, 9, 9), ("for", False, None, None),
          ("while", False, None, None),
          ("while", False, None, None),
          ("while", True, 0, 3)], str(r["loops"]))
check("unbounded located lines",
      [h["line"] for h in by_rule(r, "SP004")] == [5, 6, 8],
      str(by_rule(r, "SP004")))

# ------------------------------------------------ SP005 recursion
src = """\
function fact(n: int): int {
    if n <= 1 { return 1; }
    return wrapping_mul(n, fact(wrapping_sub(n, 1)));
}
function is_even(n: int): bool {
    if n == 0 { return true; }
    return is_odd(wrapping_sub(n, 1));
}
function is_odd(n: int): bool {
    if n == 0 { return false; }
    return is_even(wrapping_sub(n, 1));
}
function add(a: int, b: int): int { return wrapping_add(a, b); }
function add(a: int, b: int, c: int): int {
    return wrapping_add(add(a, b), c);
}
"""
r = analyze_text(src, "r.nx")
hits = by_rule(r, "SP005")
check("recursion count exact (direct+mutual, overload ok)",
      len(hits) == 3
      and r["summary"]["recursive_functions"] == 3, str(hits))
check("recursion cycles",
      {h["function"]: h["detail"]["cycle"] for h in hits}
      == {"fact": ["fact", "fact"],
          "is_even": ["is_even", "is_odd", "is_even"],
          "is_odd": ["is_odd", "is_even", "is_odd"]}, str(hits))
check("recursion kinds",
      {h["function"]: h["detail"]["kind"] for h in hits}
      == {"fact": "direct", "is_even": "mutual",
          "is_odd": "mutual"}, str(hits))
# mutual recursion across files
r = analyze_sources([
    ("a.nx", "function ping(n: int): int { return pong(n); }\n"),
    ("b.nx", "function pong(n: int): int { return ping(n); }\n")])
check("cross-file mutual recursion",
      r["summary"]["recursive_functions"] == 2
      and r["summary"]["files"] == 2, str(r["summary"]))

# ----------------------------------------------------- SP006 unsafe
src = """\
extern function dup(fd: int): int;
extern function close(fd: int): int;
function f(): int {
    unsafe { return dup(0); }
}
"""
r = analyze_text(src, "s.nx")
check("unsafe inventory default info, ok",
      r["ok"] and r["summary"]["unsafe_blocks"] == 1
      and r["summary"]["externs"] == 2
      and r["summary"]["unsafe_total"] == 3
      and r["summary"]["info"] == 3
      and r["summary"]["violations"] == 0, str(r["summary"]))
check("unsafe inventory entries exact",
      [(x["kind"], x["name"], x["line"])
       for x in r["unsafe_inventory"]]
      == [("extern", "dup", 1), ("extern", "close", 2),
          ("unsafe-block", None, 4)], str(r["unsafe_inventory"]))
r = analyze_text(src, "s.nx", forbid_unsafe=True)
check("forbid-unsafe fails all inventory",
      not r["ok"] and r["summary"]["violations"] == 3
      and all(f["severity"] == "error"
              for f in by_rule(r, "SP006")), str(r["findings"]))
code, out, _ = run_cli([], {"s.nx": src})
check("unsafe default CLI exit 0", code == 0
      and "unsafe_blocks=1 externs=2" in out, f"{code} {out}")
code, _, _ = run_cli(["--forbid-unsafe"], {"s.nx": src})
check("forbid-unsafe CLI exit 1", code == 1, str(code))

# ------------------------------------------- comments / strings
src = ('// panic("x"); Vector<int>(); while true {}\n'
       'function f(): int { let s = "panic( push("; return 1; }\n')
r = analyze_text(src, "c.nx", strict=True)
check("comments/strings do not trigger",
      r["ok"] and r["findings"] == []
      and r["summary"]["panic_sites"] == 0
      and r["summary"]["loops"] == 0, str(r["findings"]))

# ------------------------------------------------------- CLI errors
proc = subprocess.run(
    [sys.executable, str(ROOT / "tools" / "safety_profile.py")],
    capture_output=True, text=True)
check("no files exit 2", proc.returncode == 2, str(proc.returncode))
proc = subprocess.run(
    [sys.executable, str(ROOT / "tools" / "safety_profile.py"),
     "--bogus", "x.nx"], capture_output=True, text=True)
check("unknown option exit 2", proc.returncode == 2,
      str(proc.returncode))
proc = subprocess.run(
    [sys.executable, str(ROOT / "tools" / "safety_profile.py"),
     "/nonexistent/definitely-missing.nx"],
    capture_output=True, text=True)
check("missing file exit 2", proc.returncode == 2,
      str(proc.returncode))
code, _, err = run_cli([], {"bad.nx": "function f(): int {\n"})
check("unbalanced source exit 2", code == 2 and "unbalanced" in err,
      f"{code} {err}")
proc = subprocess.run(
    [sys.executable, str(ROOT / "tools" / "safety_profile.py"),
     "--help"], capture_output=True, text=True)
check("help exit 0 with usage", proc.returncode == 0
      and "usage:" in proc.stdout, proc.stdout[:120])

# JSON of a violating program parses with exact summary
code, out, _ = run_cli(["--json"], {"p.nx":
                                    'function a(): void '
                                    '{ panic("x"); }\n'})
parsed = json.loads(out)
check("violating JSON exit 1 + summary",
      code == 1 and not parsed["ok"]
      and parsed["summary"]["explicit_panics"] == 1
      and parsed["findings"][0]["rule"] == "SP001"
      and set(parsed) == {"schema", "ok", "strict",
                          "forbid_unsafe", "files", "summary",
                          "findings", "panic_sites", "loops",
                          "unsafe_inventory", "functions"},
      out[:300])

print(f"item20_safety: {checks - len(failures)}/{checks} passed")
for failure in failures:
    print(f"FAIL {failure}")
sys.exit(1 if failures else 0)
