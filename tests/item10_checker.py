#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 10 checker strength: pattern usefulness with witnesses,
binder/wildcard/guard/range patterns, coherence rejects,
if-guard bounds narrowing, loop-local slice shortening.
Every new acceptance has a negative control. Frontend-only
patterns (SEMANTICS S1.4/S9); payload enums remain absent."""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = os.environ.get("NXC", str(ROOT / "nxc-hybrid"))
SEED = str(ROOT / "nixc")
checks = 0
failures = []

def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")

def build(tmp, src, compiler=FRONTEND):
    p = tmp / "t.nx"; p.write_text(src)
    exe = tmp / "tbin"
    if exe.exists(): exe.unlink()
    r = subprocess.run([compiler, "build", str(p), "-O2", "-o", str(exe)],
                       capture_output=True, text=True, timeout=120, cwd=ROOT)
    return r, exe

def expect(tmp, name, src, stdout):
    r, exe = build(tmp, src)
    if r.returncode != 0:
        check(name, False, f"build rejected: {(r.stdout + r.stderr)[:300]}")
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
    check(name, q.returncode == 0 and q.stdout == stdout,
          f"rc={q.returncode} out={q.stdout!r} want {stdout!r}")

def expect_trap(tmp, name, src):
    r, exe = build(tmp, src)
    if r.returncode != 0:
        check(name, False, f"build rejected: {(r.stdout + r.stderr)[:300]}")
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
    check(name, q.returncode == 101, f"rc={q.returncode} want 101")

def reject(tmp, name, src, needle, compiler=FRONTEND):
    r, _ = build(tmp, src, compiler)
    check(name, r.returncode != 0 and needle in (r.stdout + r.stderr),
          f"rc={r.returncode} out={(r.stdout + r.stderr)[:300]!r}")

B = "function send_it<T:Send>(_x:T):void { print(1); }\n"
S = 'import "std/sync.nx";\n'

def main():
    with tempfile.TemporaryDirectory(dir=ROOT) as d:
        tmp = Path(d)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))
        # ---- patterns: positive
        expect(tmp, "binder match", "print(match(7, 1: 10, x: x + 1));", "8\n")
        expect(tmp, "wildcard switch",
               "switch 7 { case 1: { print(1); } case _: { print(9); } }", "9\n")
        expect(tmp, "guard fallthrough",
               "print(match(7, x if x > 10: 1, x: x));", "7\n")
        expect(tmp, "guarded duplicate allowed",
               "switch 1 { case 1 if false: { print(1); } case 1: { print(2); }"
               " default: { print(3); } }", "2\n")
        expect(tmp, "range match",
               "print(match(7, 0..5: 1, 5..10: 2, default: 3));", "2\n")
        expect(tmp, "range negative",
               "print(match(-3, -5..0: 1, default: 2));", "1\n")
        expect(tmp, "hex pattern", "print(match(255, 0xff: 1, default: 2));", "1\n")
        expect(tmp, "binary pattern", "print(match(5, 0b101: 1, default: 2));", "1\n")
        expect(tmp, "switch binder",
               "switch 7 { case 1: { print(1); } case x: { print(x); } }", "7\n")
        expect(tmp, "switch guard binder",
               "switch 7 { case x if x > 10: { print(1); } case x: { print(x); } }",
               "7\n")
        expect(tmp, "match or-pattern",
               "print(match(2, 1 | 2: 10, default: 3));", "10\n")
        expect(tmp, "enum exhaustive no default",
               "enum E { A, B }\nprint(match(E.B, E.A: 1, E.B: 2));", "2\n")
        expect(tmp, "bool exhaustive",
               "print(match(true, true: 1, false: 2));", "1\n")
        expect(tmp, "int switch fallthrough",
               "switch 7 { case 1: { print(1); } } print(2);", "2\n")
        # ---- patterns: negative controls
        reject(tmp, "witness enum",
               "enum State { cold, warm, done }\nlet s: State = State.warm;\n"
               "print(match(s, State.cold: 1, State.warm: 2));",
               "non-exhaustive match: missing State.done")
        reject(tmp, "witness switch",
               "enum State { cold, warm, done }\n"
               "switch State.cold { case State.cold: { print(1); } }",
               "non-exhaustive switch: missing State.warm, State.done")
        reject(tmp, "witness bool", "print(match(true, true: 1));",
               "non-exhaustive match: missing false")
        reject(tmp, "int match needs catch-all", "print(match(7, 1: 10));",
               "non-exhaustive match: add a default or binder arm")
        reject(tmp, "redundant default",
               "enum E { A, B }\nprint(match(E.A, E.A: 1, E.B: 2, default: 3));",
               "unreachable default arm")
        reject(tmp, "arm after catch-all",
               "print(match(7, x: x, 1: 10));", "unreachable")
        reject(tmp, "duplicate literal", "print(match(7, 1: 10, 1: 20, default: 3));",
               "duplicate")
        reject(tmp, "hex duplicate of decimal",
               "print(match(1, 0x1: 10, 1: 20, default: 3));", "duplicate")
        # Item29 fuzz (seed 20261230 idx 345): duplicate literal
        # inside one arm's or-list was accepted by the frontend,
        # rejected by the seed ("duplicate case"); S1.4 reject.
        reject(tmp, "duplicate in switch or-list",
               "enum E { A, B, C }\nlet e=E.B;\n"
               "switch e { case E.A: { print(1); }"
               " case E.B, E.B, E.C: { print(2); } }",
               "duplicate pattern")
        reject(tmp, "duplicate in switch or-list seed agrees",
               "enum E { A, B, C }\nlet e=E.B;\n"
               "switch e { case E.A: { print(1); }"
               " case E.B, E.B, E.C: { print(2); } }",
               "duplicate case", compiler=SEED)
        reject(tmp, "duplicate in match or-list",
               "print(match(2, 1 | 2 | 2: 10, default: 3));",
               "duplicate match pattern")
        reject(tmp, "literal covered by same-arm range",
               "switch 3 { case 1..5, 3: { print(1); }"
               " default: { print(2); } }",
               "duplicate pattern")
        reject(tmp, "range covered by same-arm range",
               "print(match(3, 0..10 | 2..4: 1, default: 2));",
               "unreachable range pattern")
        reject(tmp, "duplicate in guarded or-list",
               "switch 1 { case 1, 1 if true: { print(1); }"
               " default: { print(2); } }",
               "duplicate pattern")
        reject(tmp, "range subset unreachable",
               "print(match(7, 0..10: 1, 5..8: 2, default: 3));",
               "unreachable range pattern")
        reject(tmp, "empty range", "print(match(7, 5..5: 1, default: 2));",
               "empty range pattern")
        reject(tmp, "bare variant",
               "enum State { cold, warm }\n"
               "switch State.cold { case warm: { print(1); } default: { print(2); } }",
               "write State.warm")
        reject(tmp, "binder shadow", "let x=1;\nprint(match(7, x: x+1));",
               "duplicate variable")
        reject(tmp, "binder immutable",
               "switch 7 { case x: { x=9; print(x); } }", "assignment to const")
        reject(tmp, "binder scope",
               "switch 7 { case x: { print(x); } }\nprint(x);", "undefined variable")
        reject(tmp, "binder in or-list",
               "switch 7 { case 1, x: { print(1); } default: { print(2); } }",
               "or-pattern")
        reject(tmp, "guarded arm does not cover",
               "enum E { A, B }\nprint(match(E.A, E.A if false: 1, E.B: 2));",
               "missing E.A")
        reject(tmp, "guard must be bool",
               "print(match(7, x if x: 1, default: 2));", "")
        reject(tmp, "payload enum absent",
               "enum Shape { Circle(int), Square }\nprint(1);", "expected }")
        reject(tmp, "seed rejects binder pattern",
               "switch 7 { case x: { print(x); } }", "", compiler=SEED)
        # ---- coherence
        reject(tmp, "impl arity mismatch",
               S + B + "struct Pair<T,U> { a:T; b:U; }\n"
               "unsafe impl<T:Send> Send for Pair<T>;\n"
               "send_it<Pair<int,Rc<long long>>>"
               "(Pair<int,Rc<long long>>(1,Rc<long long>.new(2)));",
               "arity mismatch")
        reject(tmp, "impl non-marker bound",
               S + B + "struct Box<T> { v:T; }\n"
               "unsafe impl<T:Numeric> Send for Box<T>;\n"
               "send_it<Box<Rc<long long>>>(Box<Rc<long long>>(Rc<long long>.new(2)));",
               "not enforced")
        reject(tmp, "enum negative impl honoured",
               B + "enum E { A, B }\nimpl !Send for E;\nsend_it<E>(E.A);",
               "explicit !Send impl for E")
        reject(tmp, "duplicate impl param last position",
               S + "struct Pair<T,U> { a:T; b:U; }\n"
               "unsafe impl<U,T,T> Send for Pair<U,T>;\nprint(1);",
               "duplicate impl type parameter")
        reject(tmp, "namespace interface then struct",
               "interface Foo { function f():int; }\nstruct Foo { x:int; }\nprint(1);",
               "duplicate")
        reject(tmp, "namespace struct then interface",
               "struct Foo { x:int; }\ninterface Foo { function f():int; }\nprint(1);",
               "duplicate")
        reject(tmp, "namespace builtin bound name",
               "struct Send { x:int; }\nprint(1);", "duplicate")
        reject(tmp, "generic implements unknown",
               "struct Box<T> implements Missing { v:T; }\nprint(1);",
               "unknown method interface Missing")
        reject(tmp, "generic implements duplicate",
               "interface Read { function read():int; }\n"
               "struct Box<T> implements Read, Read { v:T; }\nprint(1);",
               "duplicate implements clause")
        expect(tmp, "coherence positive control",
               S + B + "struct Pair<T,U> { a:T; b:U; }\n"
               "unsafe impl<T:Send,U:Send> Send for Pair<T,U>;\n"
               "send_it<Pair<int,int>>(Pair<int,int>(1,2));", "1\n")
        # ---- if-guard narrowing
        expect(tmp, "if-guard narrowing",
               "let v:int[]=alloc(3);v[1]=20;let i=1;\n"
               "if i>=0 && i<len(v) { print(v[i]); }", "20\n")
        expect(tmp, "if-guard else path",
               "let v:int[]=alloc(3);v[1]=20;let i=9;\n"
               "if i<len(v) { print(v[i]); } else { print(7); }", "7\n")
        expect_trap(tmp, "if-guard mutate keeps guard",
                    "let v:int[]=alloc(3);let i=1;\n"
                    "if i<len(v) { i=9; print(v[i]); }\nprint(0);")
        expect_trap(tmp, "assert records no fact, still traps",
                    "let v:int[]=alloc(3);let i=9;\n"
                    "assert(i<len(v));\nprint(v[i]);")
        # IR: narrowed access drops one icmp uge vs assert form
        src = tmp / "n.nx"
        src.write_text("let v:int[]=alloc(3);v[1]=20;let i=1;\n"
                       "if i>=0 && i<len(v) { print(v[i]); }\n")
        ir1 = subprocess.run([FRONTEND, "ir", str(src)], capture_output=True,
                             text=True, cwd=ROOT).stdout
        src.write_text("let v:int[]=alloc(3);v[1]=20;let i=1;\n"
                       "assert(i<len(v));\nprint(v[i]);\n")
        ir2 = subprocess.run([FRONTEND, "ir", str(src)], capture_output=True,
                             text=True, cwd=ROOT).stdout
        check("narrowing elides guard in IR",
              ir1.count("icmp uge") < ir2.count("icmp uge"),
              f"if={ir1.count('icmp uge')} assert={ir2.count('icmp uge')}")
        # ---- loop-local slice shortening
        expect(tmp, "loop-local slice shorten",
               "for n in range(0,3) { let a:int[]=alloc(1); a[0]=(int)n;"
               " let s=slice(a,0,1); print(s[0]); drop(a); }", "0\n1\n2\n")
        reject(tmp, "outer slice in loop still rejects",
               "let a:int[]=alloc(1); let s=slice(a,0,1);\n"
               "for n in range(0,2) { print(s[0]); drop(a); }",
               "reused by a loop")
        reject(tmp, "loop slice later use rejects",
               "for n in range(0,2) { let a:int[]=alloc(1); let s=slice(a,0,1);"
               " print(s[0]); drop(a); print(s[0]); }",
               "still used later")
    print(f"item10_checker: {checks - len(failures)}/{checks} passed")
    for f in failures:
        print("FAIL", f)
    return 1 if failures else 0

if __name__ == "__main__":
    sys.exit(main())
