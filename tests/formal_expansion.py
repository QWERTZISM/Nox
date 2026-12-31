#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Formal expansion (0.122, Phase 4 of the fuzzing/formal plan):
must-use Result state, bounds-elision obligations, unified
defer/destructor cleanup order, and multi-binding ownership.

Layers, honestly labelled (verified models, not a verified
compiler; formal/README.md states the scope):
1. Proof check: formal/{must_use_result,bounds_elision,
   cleanup_order,multi_binding}.smt2 through z3 -- 10 theorems
   each (40 new), 2 consistency checks each.  Skipped (counted,
   never passed) only when no z3 is obtainable.
2. Negative controls: one guard-weakening mutant per model
   must turn a theorem sat, proving the checker would catch
   the weakened rule.
3. Conformance spot-checks: model predictions vs the real
   frontend on accept/reject/run templates for each rule,
   including the interleaved defer/destructor order the
   cleanup model formalizes (reverse registration, not kind
   phases) and bounds-elision IR shape (proven at() inlined,
   unproven at() keeps its call/guard and panics).
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = os.environ.get("NXC", str(ROOT / "nxc-self"))
sys.path.insert(0, str(ROOT / "tools"))

checks = 0
failures = []
skipped = []

EXPECTED = {
    "formal/must_use_result.smt2": ["sat", "sat"] + ["unsat"] * 10,
    "formal/bounds_elision.smt2": ["sat", "sat"] + ["unsat"] * 12,
    "formal/cleanup_order.smt2": ["sat", "sat"] + ["unsat"] * 10,
    "formal/multi_binding.smt2": ["sat", "sat"] + ["unsat"] * 10,
}

# (file, old, new): weakening the named guard must be caught.
MUTANTS = [
    # scope exit allowed with obligation outstanding -> M3 sat
    ("must_use_result.smt2",
     "(or (= st 2) (= st 3) (= st 4) (and (= st 1) under))",
     "true"),
    # in-bounds weakened to <= len -> B10 boundary theorem sat
    ("bounds_elision.smt2",
     "(and (<= 0 idx) (< idx l))",
     "(and (<= 0 idx) (<= idx l))"),
    # break exits every scope -> D4 sat
    ("cleanup_order.smt2",
     "(or (= x 1) (and (= x 2) (= d 2)))",
     "(or (= x 1) (and (= x 2) true))"),
    # use allowed in any state -> N2 use-after-move sat
    ("multi_binding.smt2",
     "(and (= op 0) (= (select st t) 0) (= (select br t) 0)",
     "(and (= op 0) true (= (select br t) 0)"),
]


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")


def proof_layer():
    import formal_check
    z3 = formal_check.find_z3()
    if not z3:
        skipped.append("smt proof check: no z3; proof NOT checked")
        return
    for rel, want in EXPECTED.items():
        r = subprocess.run([z3, str(ROOT / rel)],
                           capture_output=True, text=True,
                           timeout=300)
        got = [ln.strip() for ln in r.stdout.splitlines()
               if ln.strip()]
        check(f"proof {rel} (10 theorems)",
              r.returncode == 0 and got == want,
              f"rc={r.returncode} got={got} err={r.stderr[:200]}")
    for fname, old, new in MUTANTS:
        src = (ROOT / "formal" / fname).read_text()
        mutant = src.replace(old, new, 1)
        check(f"mutant applied {fname}", mutant != src)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "mutant.smt2"
            p.write_text(mutant)
            q = subprocess.run([z3, str(p)], capture_output=True,
                               text=True, timeout=300)
            got = [ln.strip() for ln in q.stdout.splitlines()
                   if ln.strip()]
            check(f"mutant caught {fname}",
                  got != EXPECTED[f"formal/{fname}"]
                  and "sat" in got[2:], str(got))


def build(tmp, src):
    p = tmp / "t.nx"
    p.write_text(src)
    exe = tmp / "tbin"
    if exe.exists():
        exe.unlink()
    r = subprocess.run([FRONTEND, "build", str(p), "-O2", "-o",
                        str(exe)], capture_output=True, text=True,
                       timeout=120, cwd=ROOT)
    return r, exe


def expect(tmp, name, src, stdout):
    r, exe = build(tmp, src)
    if r.returncode != 0:
        check(name, False,
              f"model accepts, compiler rejects: "
              f"{(r.stdout + r.stderr)[-300:]}")
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True,
                       timeout=30)
    check(name, q.returncode == 0 and q.stdout == stdout,
          f"rc={q.returncode} out={q.stdout!r} want {stdout!r}")


def expect_panic(tmp, name, src, stdout):
    r, exe = build(tmp, src)
    if r.returncode != 0:
        check(name, False,
              f"build rejected: {(r.stdout + r.stderr)[-300:]}")
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True,
                       timeout=30)
    check(name, q.returncode == 101 and q.stdout == stdout,
          f"rc={q.returncode} out={q.stdout!r} want {stdout!r}")


def expect_reject(tmp, name, src):
    r, _ = build(tmp, src)
    check(name, r.returncode != 0,
          f"model rejects, compiler accepts: {src[:160]}")


def ir_main(tmp, src):
    p = tmp / "t.nx"
    p.write_text(src)
    r = subprocess.run([FRONTEND, "ir", str(p)],
                       capture_output=True, text=True, timeout=120,
                       cwd=ROOT)
    if r.returncode != 0:
        return None
    return r.stdout.split("define i32 @main", 1)[-1] \
        .split("\ndefine ", 1)[0]


OUTCOME = ('import "std/outcome.nx";\nimport "std/vector.nx";\n'
           'function fallible():Result<long long,int> {\n'
           '  return Result<long long,int>.err(7); }\n'
           'function okval():Result<long long,int> {\n'
           '  return Result<long long,int>.ok(42); }\n')
VECTOR = 'import "std/vector.nx";\n'
TICKET = ('class Ticket {\n'
          '  public let id:int;\n'
          '  public constructor(i:int){self.id=i;}\n'
          '  destructor(){print(1000+self.id);}\n'
          '  public const function read():int { return self.id; }\n'
          '}\n')


def must_use_layer(tmp):
    # M2/M5: bare, defer and literal discards rejected
    expect_reject(tmp, "must-use bare discard", OUTCOME + "fallible();\n")
    expect_reject(tmp, "must-use defer discard",
                  OUTCOME + "defer fallible();\nprint(1);\n")
    expect_reject(tmp, "must-use literal destroy",
                  OUTCOME + "[fallible()];\n")
    # M3: never-referenced named binding rejected at scope exit
    expect_reject(tmp, "must-use unused binding",
                  OUTCOME + "let r=fallible();\nprint(1);\n")
    expect_reject(tmp, "must-use unused parameter", OUTCOME +
                  "function sink(r:Result<long long,int>):void "
                  "{ print(1); }\nsink(fallible());\n")
    # M4: overwriting unchecked rejected; M7 retry after check ok
    expect_reject(tmp, "must-use overwrite unchecked", OUTCOME +
                  "let r=fallible();\nr=okval();\n"
                  "print(r.unwrap());\n")
    expect(tmp, "must-use retry after check", OUTCOME +
           "let r=fallible();\n"
           "while r.is_err() { r=okval(); }\n"
           "print(r.unwrap());\n", "42\n")
    # M8: explicit discard forms accepted
    expect(tmp, "must-use let _ discard", OUTCOME +
           "let _ = fallible();\nprint(1);\n", "1\n")
    expect(tmp, "must-use _-prefixed binding", OUTCOME +
           "let _r=fallible();\nprint(2);\n", "2\n")
    expect(tmp, "must-use _-prefixed parameter", OUTCOME +
           "function sink(_r:Result<long long,int>):void "
           "{ print(3); }\nsink(fallible());\n", "3\n")
    # reference discharges: bind+check, transfer to callee
    expect(tmp, "must-use bind and check", OUTCOME +
           "let r=fallible();\nprint(r.is_err());\n"
           "print(r.unwrap_err());\n", "true\n7\n")
    expect(tmp, "must-use transfer to callee", OUTCOME +
           "function sink(r:Result<long long,int>):void "
           "{ print(r.unwrap_err()); }\nsink(fallible());\n", "7\n")


def bounds_layer(tmp):
    proven = VECTOR + ("let v=Vector<long long>(); v.push(10); "
                       "v.push(20); v.push(30);\n"
                       "let s:long long=0;\n"
                       "for i in range(0,v.length()) "
                       "{ s=s+v.at(i); }\nprint(s);\n")
    expect(tmp, "bounds proven range runs", proven, "60\n")
    main_ir = ir_main(tmp, proven)
    check("bounds proven at() inlined, no call/guard in main",
          main_ir is not None and "$$at(ptr" not in main_ir
          and "getelementptr inbounds" in main_ir
          and "icmp uge" not in main_ir)
    # B10/consistency 1: range(0, len+1) is not proven; guard
    # kept, access at i=len panics
    unproven = VECTOR + ("let v=Vector<long long>(); v.push(10); "
                         "v.push(20);\n"
                         "for i in range(0,v.length()+1) "
                         "{ print(v.at(i)); }\n")
    expect_panic(tmp, "bounds len+1 panics", unproven, "10\n20\n")
    main_ir = ir_main(tmp, unproven)
    # unproven at() inlines but keeps its uge bounds guard
    # branching to a panic block in main
    check("bounds len+1 keeps bounds guard in main",
          main_ir is not None and "icmp uge" in main_ir
          and "label %panic" in main_ir)
    # consistency 2: shrink in body defeats proof, guard panics
    expect_panic(tmp, "bounds shrink in loop panics", VECTOR +
                 "let v=Vector<long long>(); v.push(10); "
                 "v.push(20); v.push(30);\n"
                 "for i in range(0,v.length()) "
                 "{ print(v.at(i)); let _x=v.pop(); }\n",
                 "10\n20\n")
    # B1 offset slack: range(0, len-1) at(i+1) proven and runs;
    # at(i+2) exceeds slack, guard kept, panics at the end
    expect(tmp, "bounds offset within slack", VECTOR +
           "let v=Vector<long long>(); v.push(10); v.push(20); "
           "v.push(30);\nlet s:long long=0;\n"
           "for i in range(0,v.length()-1) { s=s+v.at(i+1); }\n"
           "print(s);\n", "50\n")
    expect_panic(tmp, "bounds offset beyond slack panics", VECTOR +
                 "let v=Vector<long long>(); v.push(10); "
                 "v.push(20);\n"
                 "for i in range(0,v.length()) "
                 "{ print(v.at(i+1)); }\n", "20\n")
    # B2/B3 guarded and plain while shapes run proven
    expect(tmp, "bounds guarded while", VECTOR +
           "let v=Vector<long long>(); v.push(10); v.push(20);\n"
           "let s:long long=0; let i:long long=0;\n"
           "while i>=0 && i<v.length() { s=s+v.at(i); i=i+1; }\n"
           "print(s);\n", "30\n")
    expect(tmp, "bounds plain while init", VECTOR +
           "let v=Vector<long long>(); v.push(10); v.push(20);\n"
           "let s:long long=0; let i:long long=0;\n"
           "while i<v.length() { s=s+v.at(i); i=i+1; }\n"
           "print(s);\n", "30\n")
    # B9 empty container: proven loop body never runs
    expect(tmp, "bounds empty vector", VECTOR +
           "let v=Vector<long long>();\nlet s:long long=0;\n"
           "for i in range(0,v.length()) { s=s+v.at(i); }\n"
           "print(s);\n", "0\n")


def cleanup_layer(tmp):
    # D2 interleaved: reverse registration, not kind phases
    expect(tmp, "cleanup interleaved defer/dtor/defer", TICKET +
           "function f(x:int):int { defer print(50); "
           "let t=Ticket(1); let u=Ticket(2); defer print(51); "
           "return x; }\nprint(f(3));\n",
           "51\n1002\n1001\n50\n3\n")
    # classic shape: defers after declarations = defers LIFO,
    # then destructors newest-first (existing template)
    expect(tmp, "cleanup defers then destructors", TICKET +
           "function f():void { let a=Ticket(1); let b=Ticket(2); "
           "defer print(8); defer print(9); print(0); }\nf();\n",
           "0\n9\n8\n1002\n1001\n")
    # D3 return path, D4 break/continue paths, D5 panic path
    expect(tmp, "cleanup on return", TICKET +
           "function f():int { let a=Ticket(1); defer print(8); "
           "return 5; }\nprint(f());\n", "8\n1001\n5\n")
    expect(tmp, "cleanup on break", TICKET +
           "for i in range(0,5) { let a=Ticket((int)i); "
           "defer print(200+(int)i); if i==2 { break; } "
           "print((int)i); }\nprint(9);\n",
           "0\n200\n1000\n1\n201\n1001\n202\n1002\n9\n")
    expect(tmp, "cleanup on continue", TICKET +
           "for i in range(0,3) { let a=Ticket((int)i); "
           "if i==1 { continue; } print((int)i); }\n",
           "0\n1000\n1001\n2\n1002\n")
    expect_panic(tmp, "cleanup none on panic", TICKET +
                 "function f():void { let a=Ticket(1); "
                 "defer print(8); panic(); }\nprint(1);\nf();\n",
                 "1\n")
    # D6 moved binding not re-cleaned; D10 middle moved skipped
    expect(tmp, "cleanup moved not re-cleaned", TICKET +
           "function f():void { let a=Ticket(1); "
           "let b=move a; print(b.read()); }\nf();\n",
           "1\n1001\n")
    # defer snapshot: argument value captured at defer statement
    expect(tmp, "defer snapshot", 
           "let x:int=2;\ndefer print(x);\nx=0;\nprint(x);\n",
           "0\n2\n")


def multi_layer(tmp):
    # N3 frame: move one binding, other stays usable
    expect(tmp, "multi move one use other", TICKET +
           "let a=Ticket(1); let b=Ticket(2);\n"
           "let c=move a;\nprint(b.read()+c.read());\n",
           "3\n1001\n1002\n")
    # N2 use-after-move of one rejected though other is fine
    expect_reject(tmp, "multi use-after-move rejected", TICKET +
                  "let a=Ticket(1); let b=Ticket(2);\n"
                  "let c=move a;\nprint(a.read()+b.read());\n")
    # N8 double drop rejected; drop one, use other accepted
    expect_reject(tmp, "multi double drop rejected", TICKET +
                  "let a=Ticket(1);\ndrop(a);\ndrop(a);\n")
    expect(tmp, "multi drop one use other", TICKET +
           "let a=Ticket(1); let b=Ticket(2);\n"
           "drop(a);\nprint(b.read());\n", "1001\n2\n1002\n")
    # N4/N9 borrow_mut on one binding does not block the other
    expect(tmp, "multi borrow one use other",
           "struct Point { x:int; y:int; }\n"
           "let p=Point(1,2); let q=Point(10,20);\n"
           "borrow_mut p as v { v.x=40; print(q.x+q.y); }\n"
           "print(p.x+p.y);\n", "30\n42\n")
    # N6/N7 collection transfer + clear: exactly once, reverse
    # index order, owned binding outside untouched until exit
    expect(tmp, "multi vector clear reverse exactly once",
           VECTOR + TICKET +
           "let v=Vector<Ticket>();\n"
           "v.push(Ticket(1)); v.push(Ticket(2)); "
           "v.push(Ticket(3));\n"
           "let a=Ticket(9);\n"
           "v.clear();\nprint(a.read());\n",
           "1003\n1002\n1001\n9\n1009\n")
    # pop transfers obligation back out
    expect(tmp, "multi vector pop transfer", VECTOR + TICKET +
           "let v=Vector<Ticket>();\n"
           "v.push(Ticket(1)); v.push(Ticket(2));\n"
           "let t=v.pop();\nprint(t.read());\n",
           "2\n1002\n1001\n")


def main():
    proof_layer()
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))
        must_use_layer(tmp)
        bounds_layer(tmp)
        cleanup_layer(tmp)
        multi_layer(tmp)
    for s in skipped:
        print(f"SKIP {s}")
    print(f"formal_expansion: {checks} checks, "
          f"{len(failures)} failures, {len(skipped)} skipped")
    for f in failures:
        print("FAIL", f)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
