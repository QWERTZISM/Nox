#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 29: S0.7 IR inspection.

SEMANTICS S0.7: the non-panic path carries no added checks
or stores; each checked operation keeps its existing
conditional branch, retargeted to a cold panic block;
programs with no panic site emit no panic runtime, site
constants, or symbol table.

This suite inspects the emitted LLVM IR text of both
drivers (frontend nxc-self and C seed nixc) for sampled
operations. It is sampled inspection, not a proof for
all programs; the elision theorems are in the Rocq
development (bounds_elision_safe et al.) and the modelled
shape in formal/rocq/theories/Closure29.v.
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SELF = str(ROOT / "nxc-self")
SEED = str(ROOT / "nixc")
checks = 0
failures = []
areas = {}


def check(area, name, ok, detail=""):
    global checks
    checks += 1
    a = areas.setdefault(area, [0, 0])
    if ok:
        a[0] += 1
    else:
        a[1] += 1
        failures.append(f"{area}/{name}: {detail}")
        print(f"FAIL {area}/{name}: {detail}")


def get_ir(tmp, src, driver):
    entry = tmp / "t.nx"
    entry.write_text(src)
    if driver == SELF:
        r = subprocess.run([SELF, "ir", str(entry)],
                           capture_output=True, text=True,
                           timeout=120, cwd=ROOT)
        return r.returncode, r.stdout + r.stderr
    out = tmp / "t.ll"
    out.unlink(missing_ok=True)
    r = subprocess.run([SEED, "ir", str(entry), "-o", str(out)],
                       capture_output=True, text=True,
                       timeout=120, cwd=ROOT)
    text = out.read_text() if out.exists() else ""
    return r.returncode, text + r.stdout + r.stderr


def function_body(ir, name):
    """IR text of the define whose symbol ends with name."""
    for m in re.finditer(r"^define .*@([A-Za-z0-9_.$]+)\(",
                         ir, re.M):
        if m.group(1).endswith(name):
            start = m.start()
            end = ir.find("\n}\n", start)
            return ir[start:end if end >= 0 else len(ir)]
    return ""


def panic_branches(body):
    return re.findall(
        r"br i1 %[A-Za-z0-9_.]+, label %[A-Za-z0-9_.]*"
        r"(?:panic|L)[A-Za-z0-9_.]*, label %[A-Za-z0-9_.]+"
        r", !prof !\{!\"branch_weights\", i32 1, i32 1000\}",
        body)


def no_site(tmp, driver, tag):
    for name, src in [
            ("hello", "print(42);\n"),
            ("wrapping-float", """
function wrap(a:int,b:int):int {
    return wrapping_add(a,b); }
function fadd(a:double,b:double):double {
    return a+b; }
print(wrap(1,2));
print(fadd(1.5,2.5));
""")]:
        rc, ir = get_ir(tmp, src, driver)
        check(tag, f"{name}-ir-ok", rc == 0, ir[:200])
        for needle in ["@nix.panic.site", "@nix.panic.symbols",
                       "define internal void @nix.panic(",
                       "call void @nix.panic("]:
            check(tag, f"{name}-no-{needle}",
                  needle not in ir,
                  f"found {needle} in no-site program")
        main = function_body(ir, "main")
        check(tag, f"{name}-main-no-cond-branch",
              "br i1" not in main, main[:300])


def checked_ops(tmp, driver, tag):
    src = """
function add(a:int,b:int):int { return a+b; }
function sub(a:long long,b:long long):long long {
    return a-b; }
function mul(a:unsigned int,b:unsigned int)
    :unsigned int { return a*b; }
function div(a:int,b:int):int { return a/b; }
function rem(a:int,b:int):int { return a%b; }
function sh(a:int,b:int):int { return a<<b; }
function castf(x:double):int { return (int)x; }
function idx(i:int):int {
    let a:int[4]=[10,20,30,40]; return a[i]; }
print(add(1,2));
"""
    rc, ir = get_ir(tmp, src, driver)
    check(tag, "checked-ir-ok", rc == 0, ir[:200])
    # One overflow intrinsic call + one weighted branch
    # per checked arithmetic op; panic block is cold
    # (placed after the ret / alloc block).
    for fn, intrinsic in [
            ("add", "llvm.sadd.with.overflow.i32"),
            ("sub", "llvm.ssub.with.overflow.i64"),
            ("mul", "llvm.umul.with.overflow.i32")]:
        body = function_body(ir, fn)
        check(tag, f"{fn}-one-intrinsic",
              body.count(f"call {{") >= 1
              and body.count(intrinsic) == 1,
              body[:400])
        check(tag, f"{fn}-one-weighted-branch",
              len(panic_branches(body)) == 1, body[:400])
        if tag == "frontend":
            # Panic block relocated after the ret (cold).
            check(tag, f"{fn}-panic-cold",
                  body.find("ret ") >= 0
                  and body.find("call void @nix.panic(")
                  > body.find("ret "),
                  body[:400])
        else:
            # Seed: branch is weighted 1/1000 (checked
            # above) but the panic block is emitted inline
            # before the ok block, not relocated. Labelled
            # deviation, not hidden.
            check(tag, f"{fn}-panic-weighted-inline",
                  "call void @nix.panic(" in body,
                  body[:400])
        check(tag, f"{fn}-no-extra-store",
              body.count("store ") == 2,
              f"stores={body.count('store ')} {body[:300]}")
    # Seed combines the cast range test into one branch
    # and splits the index test into two; frontend the
    # reverse. Both keep weighted panic branches only.
    counts = ([("div", 2), ("rem", 2), ("sh", 1),
               ("castf", 2), ("idx", 1)] if tag == "frontend"
              else [("div", 2), ("rem", 2), ("sh", 1),
                    ("castf", 1), ("idx", 2)])
    for fn, want in counts:
        body = function_body(ir, fn)
        check(tag, f"{fn}-weighted-branches-{want}",
              len(panic_branches(body)) == want,
              f"got {len(panic_branches(body))} {body[:400]}")
        check(tag, f"{fn}-panic-call",
              "call void @nix.panic(ptr @nix.panic.site"
              in body, body[:300])
    # Site constants + symbol table + runtime present
    # exactly because sites exist.
    for needle in ["@nix.panic.site0", "@nix.panic.symbols",
                   "define internal void @nix.panic("]:
        check(tag, f"runtime-present-{needle}",
              needle in ir, f"missing {needle}")


def elision(tmp, driver, tag):
    src = """
function proven():int {
    let a:int[4]=[1,2,3,4]; let s:int=0;
    for i in range(0,4) { s=wrapping_add(s,a[i]); }
    return s; }
print(proven());
"""
    rc, ir = get_ir(tmp, src, driver)
    check(tag, "proven-ir-ok", rc == 0, ir[:200])
    body = function_body(ir, "proven")
    if tag == "frontend":
        # The loop's own conditional branch is fine; what
        # must not appear is a panic site for the proven
        # index.
        check(tag, "proven-no-panic-site",
              "@nix.panic.site" not in ir, ir[-400:])
        check(tag, "proven-no-panic-call",
              "call void @nix.panic(" not in body, body[:300])
    else:
        # Seed elision is weaker: the range index is i64,
        # so the seed keeps a checked cast and a checked
        # index here. Labelled, not hidden; S0.7's
        # no-added-checks claim for proven indices is
        # frontend-scoped.
        check(tag, "proven-seed-keeps-checks-labelled",
              "@nix.panic.site" in ir
              and "call void @nix.panic(" in body,
              body[:300])


def explicit(tmp, driver, tag):
    src = """
function boom(x:int):int {
    if x<0 { panic("negative"); }
    return x; }
print(boom(1));
"""
    rc, ir = get_ir(tmp, src, driver)
    check(tag, "explicit-ir-ok", rc == 0, ir[:200])
    body = function_body(ir, "boom")
    check(tag, "explicit-panic-call",
          "call void @nix.panic(ptr @nix.panic.site" in body,
          body[:300])
    check(tag, "explicit-site-constant",
          "@nix.panic.site0" in ir, ir[-300:])


def main():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        for driver, tag in [(SELF, "frontend"), (SEED, "seed")]:
            no_site(tmp, driver, tag)
            checked_ops(tmp, driver, tag)
            elision(tmp, driver, tag)
            explicit(tmp, driver, tag)
    print()
    for area in sorted(areas):
        p, f = areas[area]
        print(f"{area}: pass={p} fail={f}")
    print(f"item29_ir_inspection: "
          f"{checks - len(failures)}/{checks} checks, "
          f"{len(failures)} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
