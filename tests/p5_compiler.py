#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compiler lowering tranche A (0.122, Xu-queue clean-room).

Generic LLVM lowering techniques only; no Xu code, text,
tables, or syntax. Checked arithmetic still panics with
exit 101 and wrapping_* stays explicit-only.

1.3 Cold overflow layout + range-proven elision: panic
    blocks already deferred to function end; guard branches
    now carry branch_weights (fallthrough hot, panic cold).
    Identity/annihilator operands, both-constant results
    fitting the target width, constant nonzero divisors
    (not -1 signed), and in-range constant shift counts
    emit the plain operator with no intrinsic/guard. Every
    other pair keeps the checked intrinsic and cold guard,
    including both-constant results that overflow the
    width (runtime panic, not a compile error).
1.4 Branchless pure conditional logic: an &&/|| right side
    that is one scalar/bool leaf or a comparison of two
    such leaves combines with and/or i1 instead of a
    branch+phi diamond. Calls, indexing, fields, records,
    and trapping subexpressions keep exact short-circuit
    branching (negative controls below).
1.11/1.12 Effects metadata only where proven: fixed libc
    strcmp/puts (frontend) and strlen/memcpy/memchr (C
    seed) declarations carry nocapture/readonly/memory
    attributes; sret/copy-buffer noalias already existed.
    User externs, hooks, and receivers get no attributes.
1.13 Inliner hints: accessor bodies within 192 statement-
    tree bytes and plain bodies within 96, with no loop or
    switch node, get inlinehint (never alwaysinline).
1.7 Opt-in target profile already existed (--cpu
    generic|x86-64-v2|v3|v4, default generic); pinned here.

Remaining, honestly: no range facts for non-constant
operands (bounds facts do not reach arithmetic), no
statement-level if/else select diamond in the frontend
(LLVM O2 simplifycfg owns that shape), strlen/memcpy/
memchr declarations live in bootstrap/runtime.nx so the
frontend copies carry no attributes yet, and no
nounwind/readonly claims on user functions.
"""
import os
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = os.environ.get("NXC", str(ROOT / "nxc-self"))
checks = 0
failures = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")


def build(tmp, src, extra=()):
    p = tmp / "t.nx"
    p.write_text(src)
    exe = tmp / "tbin"
    if exe.exists():
        exe.unlink()
    r = subprocess.run([FRONTEND, "build", str(p), "-O2",
                        *extra, "-o", str(exe)],
                       capture_output=True, text=True,
                       timeout=60, cwd=ROOT)
    return r, exe


def expect(tmp, name, src, stdout, extra=()):
    r, exe = build(tmp, src, extra)
    if r.returncode != 0:
        check(name, False,
              f"build rejected: {(r.stdout + r.stderr)[:300]}")
        return
    q = subprocess.run([str(exe)], capture_output=True,
                       text=True, timeout=30)
    check(name, q.returncode == 0 and q.stdout == stdout,
          f"rc={q.returncode} out={q.stdout!r} "
          f"err={q.stderr[:200]!r} want {stdout!r}")


def expect_panic(tmp, name, src, stdout=""):
    r, exe = build(tmp, src)
    if r.returncode != 0:
        check(name, False,
              f"build rejected: {(r.stdout + r.stderr)[:300]}")
        return
    q = subprocess.run([str(exe)], capture_output=True,
                       text=True, timeout=30)
    check(name, q.returncode == 101 and q.stdout == stdout,
          f"rc={q.returncode} out={q.stdout!r} "
          f"err={q.stderr[:200]!r}")


def ir_of(tmp, src):
    p = tmp / "t.nx"
    p.write_text(src)
    r = subprocess.run([FRONTEND, "ir", str(p)],
                       capture_output=True, text=True,
                       timeout=60, cwd=ROOT)
    return r


def body_of(ir, needle):
    start = ir.find(needle)
    if start < 0:
        return ""
    end = ir.find("\n}\n", start)
    return ir[start:end if end >= 0 else len(ir)]


def main():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)

        # 1.3 cold layout: weights on the guard, panic block
        # deferred past the allocation block.
        src = ("function f(x:long long):long long "
               "{ return x+1; }\nprint(f(41));\n")
        r = ir_of(tmp, src)
        body = body_of(r.stdout, "define i64 @mini_f")
        check("guard branch_weights",
              r.returncode == 0 and
              '!prof !{!"branch_weights", i32 1, i32 1000}'
              in body, body[:400])
        check("panic block deferred cold",
              0 <= body.find("alloc:") <
              body.find("panic", body.find("alloc:"))
              and "call void @nix.panic" in body, body[:400])
        expect(tmp, "checked add runs", src, "42\n")
        expect_panic(tmp, "overflow still panics 101",
                     "let x=9223372036854775807;\n"
                     "print(x+1);\n")
        expect_panic(tmp, "oob still panics 101",
                     "let s=\"abc\";\nprint(s[9]);\n")

        # 1.3 elision: identity, both-constant in width,
        # constant divisor, constant shift count.
        src = ("function f(x:long long):long long {\n"
               "    let a=x+0; let b=2+3; let c=a*1;\n"
               "    let d=c/2; let e=d<<3;\n"
               "    return e; }\nprint(f(40));\n")
        r = ir_of(tmp, src)
        body = body_of(r.stdout, "define i64 @mini_f")
        check("proven arithmetic has no overflow intrinsic",
              r.returncode == 0 and
              "with.overflow" not in body and
              "branch_weights" not in body, body[:600])
        expect(tmp, "proven arithmetic runs", src, "160\n")

        # Non-proven pairs keep the checked form.
        src = ("function f(x:long long,y:long long)"
               ":long long { return x+y; }\n"
               "print(f(1,2));\n")
        r = ir_of(tmp, src)
        body = body_of(r.stdout, "define i64 @mini_f")
        check("unproven add keeps intrinsic and guard",
              "sadd.with.overflow" in body and
              "branch_weights" in body, body[:400])
        expect_panic(tmp, "both-constant overflow panics",
                     "let a:int=2000000000+2000000000;\n"
                     "print(a);\n")
        expect_panic(tmp, "narrow constant overflow panics",
                     "let a:i8=100+100;\nprint(a);\n")
        expect_panic(tmp, "constant zero divisor panics",
                     "let x=10;\nprint(x/0);\n")
        expect_panic(tmp, "constant big shift panics",
                     "let x=1;\nprint(x<<64);\n")
        expect_panic(tmp, "min/-1 still panics",
                     "let x=-9223372036854775808;\n"
                     "let y=0-1;\nprint(x/y);\n")
        expect(tmp, "wrapping stays explicit",
               "let x=9223372036854775807;\n"
               "print(wrapping_add(x,1));\n",
               "-9223372036854775808\n")

        # 1.4 branchless pure &&/||.
        src = ("function f(x:long long,flag:bool)"
               ":long long {\n"
               "    if x>0 && flag { return 1; }\n"
               "    if flag || x<0 { return 2; }\n"
               "    return 3; }\n"
               "print(f(1,true));\nprint(f(1,false));\n"
               "print(f(0-1,false));\n")
        r = ir_of(tmp, src)
        body = body_of(r.stdout, "define i64 @mini_f")
        check("pure &&/|| branchless",
              r.returncode == 0 and "and i1" in body and
              "or i1" in body and "phi i1" not in body,
              body[:600])
        expect(tmp, "pure &&/|| runs", src, "1\n3\n2\n")

        # Negative controls: side effects and traps keep
        # exact short-circuit evaluation.
        src = ("function side():bool { print(9); "
               "return true; }\n"
               "let flag=false;\n"
               "if flag && side() { print(1); }\n"
               "print(2);\n")
        r = ir_of(tmp, src)
        check("call rhs keeps phi diamond",
              r.returncode == 0 and "phi i1" in r.stdout,
              r.stdout[:400])
        expect(tmp, "call rhs short-circuits", src, "2\n")
        expect(tmp, "trapping rhs short-circuits",
               "let x=0;\n"
               "if x!=0 && 10/x>1 { print(1); }\n"
               "print(2);\n", "2\n")

        # 1.13 inlinehint for tiny/accessor, not for loops.
        src = ("class Counter {\n"
               "    public property value:long long;\n"
               "    public constructor(start:long long) "
               "{ self.value=start; }\n"
               "    public get double():long long "
               "{ return self.value*2; }\n"
               "}\n"
               "function tiny(x:long long):long long "
               "{ return x+1; }\n"
               "function big(x:long long):long long {\n"
               "    let s=x;\n"
               "    while s<100 { s=s+1; }\n"
               "    return s; }\n"
               "let c=Counter(21);\n"
               "print(c.double+tiny(0)+big(0));\n")
        r = ir_of(tmp, src)
        defines = [ln for ln in r.stdout.splitlines()
                   if ln.startswith("define")]
        check("accessor inlinehint",
              any("$get$double" in ln and
                  "inlinehint" in ln for ln in defines),
              repr(defines))
        check("tiny function inlinehint",
              any("@mini_tiny" in ln and
                  "inlinehint" in ln for ln in defines),
              repr(defines))
        check("loop function no inlinehint",
              any("@mini_big" in ln and
                  "inlinehint" not in ln for ln in defines),
              repr(defines))
        check("no alwaysinline anywhere",
              "alwaysinline" not in r.stdout, "")
        expect(tmp, "inlinehint sample runs", src, "143\n")

        # 1.11/1.12 effects on fixed libc declarations.
        src = 'print("a"=="b");\nprint("hi");\n'
        r = ir_of(tmp, src)
        check("strcmp effects metadata",
              "declare i32 @strcmp(ptr nocapture readonly,"
              "ptr nocapture readonly) nounwind "
              "memory(argmem: read)" in r.stdout,
              r.stdout[:400])
        check("puts readonly parameter",
              "declare i32 @puts(ptr nocapture readonly)"
              in r.stdout, r.stdout[:400])
        expect(tmp, "effects sample runs", src,
               "false\nhi\n")

        # 1.7 opt-in target profile (already existed).
        expect(tmp, "cpu v3 build runs",
               'print("hello");\n', "hello\n",
               extra=("--cpu", "x86-64-v3"))
        r, _ = build(tmp, 'print("hello");\n',
                     extra=("--cpu", "bogus"))
        check("cpu bogus rejected", r.returncode != 0,
              f"rc={r.returncode}")

        # Top-level style pinned: no main() required.
        expect(tmp, "top-level print", 'print("hello");\n',
               "hello\n")

    print(f"{checks} p5_compiler checks, "
          f"{len(failures)} failures")
    for failure in failures:
        print("FAIL", failure)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
