#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Formal compiler tranche (0.108): semantics/checker models
connected to the implementation, honestly labelled.

Layers (formal/README.md states the scope; this is NOT a
CompCert-style verified compiler):
1. Proof check: formal/*.smt2 through z3 (tools/formal_check.py)
   -- 0.102 ownership (13) + Send/Sync (20) + 0.108 core
   semantics (16) + branch join (12) theorems.  Negative
   controls mutate the new models and must be caught.  Skipped
   (counted) only when no z3 is obtainable on the box.
2. Translation validation: generated core-subset programs are
   validated per program by tools/translation_validate.py
   (reference semantics vs IR lowering shape vs executed
   output/trap).  Negative controls tamper with IR/counts and
   must be caught; out-of-subset input is labelled, not passed.
3. Branch-join conformance: the strict join-equality checker
   model (formal/branch_join.smt2) vs the real compiler on
   if/else/loop ownership templates, exactly-once destruction
   observed on accepted programs.
4. Expanded ownership conformance: seeded two-binding
   operation sequences (the 0.102 suite covers one binding to
   length 3 exhaustively + length 6 seeded; this adds
   interleaved bindings), verdicts predicted by the model.
"""
import itertools
import os
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = os.environ.get("NXC", str(ROOT / "nxc-self"))
sys.path.insert(0, str(ROOT / "tools"))
import translation_validate as tv  # noqa: E402

checks = 0
failures = []
skipped = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")


def skip(name, why):
    skipped.append(f"{name}: {why}")


# ---------- layer 1: SMT proof check + negative controls ----------
def proof_layer():
    r = subprocess.run([sys.executable, str(ROOT / "tools/formal_check.py")],
                       capture_output=True, text=True, timeout=600)
    if r.returncode == 3:
        skip("smt proof check", "no z3 on this box; proof NOT checked")
        return
    check("smt proof check (69 theorems)", r.returncode == 0,
          (r.stdout + r.stderr)[-500:])
    import formal_check
    z3 = formal_check.find_z3()
    mutants = [
        ("branch_join.smt2",
         "(and (= s1 s2) (= sh1 sh2) (= m1 m2))",
         "(and (= sh1 sh2) (= m1 m2))"),
        ("core_semantics.smt2",
         "(define-fun trap-add ((a Int) (b Int)) Bool\n  (not (in32 (+ a b))))",
         "(define-fun trap-add ((a Int) (b Int)) Bool\n  false)"),
    ]
    for fname, old, new in mutants:
        src = (ROOT / "formal" / fname).read_text()
        mutant = src.replace(old, new, 1)
        check(f"negative control mutation applied {fname}", mutant != src)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "mutant.smt2"
            p.write_text(mutant)
            q = subprocess.run([z3, str(p)], capture_output=True,
                               text=True, timeout=300)
            got = [ln.strip() for ln in q.stdout.splitlines() if ln.strip()]
            check(f"negative control caught {fname}",
                  got != formal_check.EXPECTED[f"formal/{fname}"]
                  and "sat" in got[2:], str(got))


# ---------- layer 2: translation validation, generated programs --
def tv_programs():
    progs = []
    # arithmetic shapes over edge-ish values
    vals = [(17, 5, 3), (-17, 5, -3), (100000, 2000, 7),
            (2147483647, 0, 1), (-2147483647, 1, 2), (0, 0, 9),
            (123456, -789, 11), (-1000000, 999, -13)]
    exprs = ["a+b*c", "(a-b)*(c+2)", "a/b+c", "a%b-c", "a*a-b",
             "0-a+b", "a/(c+4)+b%(c+3)"]
    for a, b, c in vals:
        for e in exprs:
            progs.append(f"let a:int={a};\nlet b:int={b};\n"
                         f"let c:int={c};\nprint({e});\nprint(a);\n")
    # branch selection for every comparison, both outcomes
    for op in ("<", ">", "<=", ">=", "==", "!="):
        for x, y in ((3, 4), (4, 4), (5, 4), (-1, 0)):
            progs.append(
                f"let x:int={x};\nlet y:int={y};\n"
                f"if x{op}y {{ print(1); }} else {{ print(0); }}\n"
                f"if y{op}x {{ print(2); }}\nprint(x+y);\n")
    # while loops: accumulation, countdown, nested, early trap-free
    for n in (0, 1, 5, 17, 100):
        progs.append(
            f"let i:int=0;\nlet s:int=0;\n"
            f"while i<{n} {{ s=s+i*i-i; i=i+1; }}\nprint(s);\nprint(i);\n")
        progs.append(
            f"let i:int={n};\nlet s:int=1;\n"
            f"while i>1 {{ s=s*i; i=i-1; }}\nprint(s);\n")
    for n in (3, 6):
        progs.append(
            f"let i:int=0;\nlet s:int=0;\n"
            f"while i<{n} {{ let j:int=0;\n"
            f"while j<{n} {{ s=s+i*j; j=j+1; }}\n i=i+1; }}\n"
            f"print(s);\n")
    # trapping programs: stdout prefix + exit 101 must match
    progs += [
        "let x:int=2147483647;\nprint(1);\nprint(x+1);\nprint(2);\n",
        "let x:int=-2147483648;\nprint(x-1);\n",
        "let x:int=100000;\nprint(x*x);\n",
        "let x:int=17;\nlet z:int=0;\nprint(3);\nprint(x/z);\n",
        "let x:int=17;\nlet z:int=0;\nprint(x%z);\n",
        "let x:int=-2147483648;\nlet m:int=-1;\nprint(x/m);\n",
        "let x:int=-2147483648;\nprint(-x);\n",
        "let i:int=0;\nwhile i<10 { print(i); i=i+1000000000; }\n",
    ]
    # nested branch/loop sequencing
    rng = random.Random(108)
    for _ in range(24):
        a, b, n = rng.randint(-50, 50), rng.randint(2, 9), rng.randint(0, 12)
        progs.append(
            f"let a:int={a};\nlet i:int=0;\nlet s:int=0;\n"
            f"while i<{n} {{ if i%{b}==0 {{ s=s+a; }} "
            f"else {{ s=s-i; }}\n i=i+1; }}\n"
            f"print(s);\nif s>=0 {{ print(1); }} else {{ print(0); }}\n")
    return progs


def tv_layer(tmp):
    progs = tv_programs()
    for i, src in enumerate(progs):
        try:
            ok, detail = tv.validate_source(src, FRONTEND, tmp)
        except tv.OutOfSubset as e:
            ok, detail = False, f"generated program out of subset: {e}"
        check(f"translation validation #{i}", ok, f"{detail}\n{src}")
    print(f"formal_compiler translation validation: {len(progs)} programs")
    # negative controls: tampered IR / counts must be caught
    src = "let x:int=40;\nlet y:int=x+2;\nprint(y);\n"
    body, counts = tv.parse_source(src)
    src_path = tmp / "tv.nx"
    src_path.write_text(src)
    ir = subprocess.run([FRONTEND, "ir", str(src_path)],
                        capture_output=True, text=True, timeout=120,
                        cwd=ROOT).stdout
    check("tv negative control: clean IR passes",
          tv.check_ir(counts, ir) == [], str(tv.check_ir(counts, ir)))
    mutant = ir.replace("llvm.sadd.with.overflow.i32", "llvm.add.i32")
    check("tv negative control: unchecked add caught",
          tv.check_ir(counts, mutant) != [])
    bad_counts = dict(counts, **{"print": counts["print"] + 1})
    check("tv negative control: phantom print caught",
          tv.check_ir(bad_counts, ir) != [])
    try:
        tv.parse_source('let s:string="hi";\nprint(s);\n')
        check("tv out-of-subset labelled", False, "string program parsed")
    except tv.OutOfSubset:
        check("tv out-of-subset labelled", True)


# ---------- layers 3+4: join + two-binding conformance -----------
TICKET = ('class Ticket { public let id:int;'
          ' public constructor(i:int){self.id=i;}'
          ' destructor(){print("D",self.id);}'
          ' public const function read():int { return self.id; } }\n')


def build(tmp, src):
    p = tmp / "t.nx"
    p.write_text(src)
    exe = tmp / "tbin"
    if exe.exists():
        exe.unlink()
    r = subprocess.run([FRONTEND, "build", str(p), "-O2", "-o", str(exe)],
                       capture_output=True, text=True, timeout=120,
                       cwd=ROOT)
    return r, exe


def verdict(tmp, name, src, accept, stdout=None):
    r, exe = build(tmp, src)
    if accept:
        if r.returncode != 0:
            check(name, False, "model accepts, compiler rejects: "
                  + (r.stdout + r.stderr)[-300:])
            return
        q = subprocess.run([str(exe)], capture_output=True,
                           text=True, timeout=30)
        ok = q.returncode == 0 and (stdout is None or q.stdout == stdout)
        check(name, ok, f"rc={q.returncode} out={q.stdout!r} want {stdout!r}")
    else:
        check(name, r.returncode != 0,
              f"model rejects, compiler accepts: {src[:200]}")


def join_layer(tmp):
    # (name, body after Ticket, accept, stdout) -- strict join
    # equality: both arms must end in the identical state
    cases = [
        ("move both arms", "let t=Ticket(1); let c:int=0;"
         " if c>0 { let u=move t; print(u.read()); }"
         " else { let v=move t; print(v.read()); } print(0);",
         True, "1\nD 1\n0\n"),
        ("move one arm, no later use", "let t=Ticket(1); let c:int=0;"
         " if c>0 { let u=move t; print(u.read()); } print(0);",
         False, None),
        ("move else arm only", "let t=Ticket(1); let c:int=1;"
         " if c>0 { print(9); }"
         " else { let v=move t; print(v.read()); } print(0);",
         False, None),
        ("drop both arms", "let t=Ticket(1); let c:int=1;"
         " if c>0 { drop(t); } else { drop(t); } print(0);",
         True, "D 1\n0\n"),
        ("drop one arm, no later use", "let t=Ticket(1); let c:int=0;"
         " if c>0 { drop(t); } print(0);", False, None),
        ("use both arms, owned after join", "let t=Ticket(1); let c:int=0;"
         " if c>0 { print(t.read()); } else { print(2); }"
         " print(t.read());", True, "2\n1\nD 1\n"),
        ("borrow both arms", "let t=Ticket(1); let c:int=1;"
         " if c>0 { borrow t as v { print(v.read()); } }"
         " else { borrow_mut t as v { print(v.read()); } }"
         " print(t.read());", True, "1\n1\nD 1\n"),
        ("nested join move all leaves", "let t=Ticket(1); let c:int=1;"
         " let d:int=0;"
         " if c>0 { if d>0 { let u=move t; print(u.read()); }"
         " else { let u=move t; print(u.read()); } }"
         " else { let v=move t; print(v.read()); } print(0);",
         True, "1\nD 1\n0\n"),
        ("nested join one leaf owned", "let t=Ticket(1); let c:int=1;"
         " let d:int=0;"
         " if c>0 { if d>0 { let u=move t; print(u.read()); }"
         " else { print(9); } }"
         " else { let v=move t; print(v.read()); } print(0);",
         False, None),
        ("loop use keeps owned", "let t=Ticket(1);"
         " for i in range(0,2) { print(t.read()); } print(0);",
         True, "1\n1\n0\nD 1\n"),
        ("loop move rejected", "let t=Ticket(1);"
         " for i in range(0,2) { let u=move t; print(u.read()); }"
         " print(0);", False, None),
        ("loop drop rejected", "let t=Ticket(1);"
         " for i in range(0,2) { drop(t); } print(0);", False, None),
        ("loop borrow each iteration", "let t=Ticket(1);"
         " for i in range(0,2) { borrow t as v { print(v.read()); } }"
         " print(0);", True, "1\n1\n0\nD 1\n"),
        ("fresh resource per iteration", "for i in range(0,2) {"
         " let t=Ticket((int)i); print(t.read()); } print(0);",
         True, "0\nD 0\n1\nD 1\n0\n"),
        ("move in loop then break arm", "let t=Ticket(1);"
         " for i in range(0,2) { if i==0 { let u=move t;"
         " print(u.read()); } } print(0);", False, None),
        ("two bindings independent joins",
         "let a=Ticket(1); let b=Ticket(2); let c:int=1;"
         " if c>0 { let u=move a; print(u.read()); }"
         " else { let u=move a; print(u.read()); }"
         " print(b.read());", True, "1\nD 1\n2\nD 2\n"),
        ("second binding mixed join",
         "let a=Ticket(1); let b=Ticket(2); let c:int=1;"
         " if c>0 { let u=move b; print(u.read()); }"
         " print(a.read());", False, None),
        ("defer in both arms once", "let t=Ticket(1); let c:int=0;"
         " if c>0 { defer print(8); } else { defer print(9); }"
         " print(0);", True, "9\n0\nD 1\n"),
    ]
    for name, body, accept, stdout in cases:
        verdict(tmp, "join " + name, TICKET + body + "\n", accept, stdout)
    print(f"formal_compiler branch-join conformance: {len(cases)} cases")


def two_binding_layer(tmp):
    ops = ["use", "move", "drop", "borrow", "defer"]
    rng = random.Random(1080)
    seqs = []
    for _ in range(60):
        seqs.append([(rng.choice("tu"), rng.choice(ops))
                     for _ in range(5)])
    # exhaustive short interleavings over use/move/drop
    for seq in itertools.product([("t", "use"), ("t", "move"),
                                  ("u", "use"), ("u", "drop")], repeat=3):
        seqs.append(list(seq))
    for idx, seq in enumerate(seqs):
        state = {"t": "owned", "u": "owned"}
        accept = True
        lines = []
        for i, (name, op) in enumerate(seq):
            if op == "defer":
                lines.append("defer print(9);")
                continue
            if state[name] != "owned":
                accept = False
            if op == "use":
                lines.append(f"print({name}.read());")
            elif op == "move":
                lines.append(f"let m{idx}_{i}=move {name};"
                             f" print(m{idx}_{i}.read());")
                state[name] = "moved"
            elif op == "drop":
                lines.append(f"drop({name});")
                state[name] = "dropped"
            elif op == "borrow":
                lines.append(f"borrow {name} as v"
                             f" {{ print(v.read()); }}")
        src = (TICKET + "let t=Ticket(1);\nlet u=Ticket(2);\n"
               + "\n".join(lines) + "\n")
        r, exe = build(tmp, src)
        name = f"two-binding #{idx} {seq}"
        if accept and r.returncode != 0:
            check(name, False, "model accepts, compiler rejects: "
                  + (r.stdout + r.stderr)[-300:])
        elif not accept and r.returncode == 0:
            check(name, False, "model rejects, compiler accepts")
        elif accept:
            q = subprocess.run([str(exe)], capture_output=True,
                               text=True, timeout=30)
            check(name, q.returncode == 0
                  and q.stdout.count("D 1") == 1
                  and q.stdout.count("D 2") == 1,
                  f"rc={q.returncode} out={q.stdout!r}")
        else:
            check(name, True)
    print(f"formal_compiler two-binding conformance: {len(seqs)} programs")


def main():
    proof_layer()
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))
        tv_layer(tmp)
        join_layer(tmp)
        two_binding_layer(tmp)
    for s in skipped:
        print(f"SKIP {s}")
    if failures:
        for f in failures[:40]:
            print(f"FAIL {f}")
        print(f"formal_compiler: {checks - len(failures)}/{checks} "
              f"passed, {len(skipped)} skipped")
        return 1
    print(f"formal_compiler: {checks} PASS, {len(skipped)} skipped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
