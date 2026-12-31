#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 25 tranche B differential harness: the Rocq checker model
(formal/rocq/theories/Checker.v) vs the real frontend (item 10).

The Python model below mirrors Checker.v definitions exactly:
coverb (guarded arm covers nothing), underlying pattern for
usefulness, lit_leaves duplicate rule, exhaustive over a finite
domain / catch-all over Z, coherentb (one impl per (trait,ty)),
impl_wfb (arity + marker bounds).  Prediction for a match:
accept iff exhaustive AND every arm useful w.r.t. earlier arms
AND no literal leaf already covered by an earlier arm AND no
empty range.  Generated match/coherence cases are compared
against `nxc-hybrid check`; a runtime subset is built and run
and compared against first-match semantics; narrowing cases are
built/run (trap = exit 101) plus an IR guard-elision count.

Labelled gaps (not generated): binder/wildcard inside or-lists
(model allows, checker bars), payload/nested patterns (absent
from the language), orphan rule (absent), guard expressions
beyond constant/binder comparisons, switch syntax (match only;
item10 covers switch), seed compiler (frontend-only patterns).
"""
import itertools, os, random, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = os.environ.get("NXC", str(ROOT / "nxc-hybrid"))
checks = 0
failures = []
by_cat = {}

def check(cat, name, ok, detail=""):
    global checks
    checks += 1
    by_cat.setdefault(cat, [0, 0])
    by_cat[cat][1] += 1
    if ok:
        by_cat[cat][0] += 1
    else:
        failures.append(f"{cat}/{name}: {detail}")

# ---------- Python mirror of Checker.v ----------
# pat: ('wild',) ('bind',) ('lit',z) ('range',lo,hi)
#      ('or',p,q) ('guard',p)   -- default is wild for coverage
def coverb(p, v):
    k = p[0]
    if k in ("wild", "bind"):
        return True
    if k == "lit":
        return v == p[1]
    if k == "range":
        return p[1] <= v < p[2]
    if k == "or":
        return coverb(p[1], v) or coverb(p[2], v)
    if k == "guard":
        return False
    raise ValueError(p)

def matchb(p, v, guard_val=True):
    # guard_val: the harness only generates `if false` / `if x > c`
    # guards whose value the caller supplies per subject.
    if p[0] == "guard":
        return matchb(p[1], v, guard_val) and guard_val
    if p[0] == "or":
        return matchb(p[1], v, guard_val) or matchb(p[2], v, guard_val)
    return coverb(p, v)

def underlying(p):
    if p[0] == "guard":
        return underlying(p[1])
    if p[0] == "or":
        return ("or", underlying(p[1]), underlying(p[2]))
    return p

def catchallb(p):
    if p[0] in ("wild", "bind"):
        return True
    if p[0] == "or":
        return catchallb(p[1]) or catchallb(p[2])
    return False

def lit_leaves(p):
    if p[0] == "lit":
        return [p[1]]
    if p[0] == "or":
        return lit_leaves(p[1]) + lit_leaves(p[2])
    if p[0] == "guard":
        return lit_leaves(p[1])
    return []

def covered(prev, v):
    return any(coverb(p, v) for p in prev)

def bounds(p):
    # (lo_bound, hi_bound) as in Checker.v
    if p[0] == "lit":
        return (p[1], p[1] + 1)
    if p[0] == "range":
        return (p[1], p[2])
    if p[0] == "or":
        a, b = bounds(p[1]), bounds(p[2])
        return (min(a[0], b[0]), max(a[1], b[1]))
    return (0, 0)

def candidates(domain, arms):
    if domain is not None:
        return list(domain)
    lo = min([0] + [bounds(p)[0] for p in arms]) - 1
    hi = max([0] + [bounds(p)[1] for p in arms]) + 1
    return list(range(lo, hi + 1))

def useful(domain, prev, p):
    return any(coverb(underlying(p), v) and not covered(prev, v)
               for v in candidates(domain, [underlying(p)] + prev))

def predict_match(domain, arms):
    if any(p[0] == "range" and p[2] <= p[1] for p in
           [q for a in arms for q in [underlying(a)]]):
        return False
    if domain is None:
        exhaustive = any(catchallb(p) for p in arms)
    else:
        exhaustive = all(covered(arms, v) for v in domain)
    if not exhaustive:
        return False
    for i, arm in enumerate(arms):
        prev = arms[:i]
        if not useful(domain, prev, arm):
            return False
        if any(covered(prev, z) for z in lit_leaves(arm)):
            return False
    return True

def coherentb(keys):
    return len(set(keys)) == len(keys)

def impl_wfb(markers, arity, ty_arity, bounds_):
    return arity == ty_arity and all(b in markers for b in bounds_)

# ---------- compiler drivers ----------
def run_check(tmp, src):
    p = tmp / "t.nx"; p.write_text(src)
    r = subprocess.run([FRONTEND, "check", str(p)],
                       capture_output=True, text=True, timeout=60, cwd=ROOT)
    return r.returncode == 0, (r.stdout + r.stderr)[:240]

def build_run(tmp, src):
    p = tmp / "t.nx"; p.write_text(src)
    exe = tmp / "tbin"
    if exe.exists():
        exe.unlink()
    r = subprocess.run([FRONTEND, "build", str(p), "-O2", "-o", str(exe)],
                       capture_output=True, text=True, timeout=120, cwd=ROOT)
    if r.returncode != 0:
        return None, (r.stdout + r.stderr)[:240]
    q = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
    return (q.returncode, q.stdout), ""

def diff_match(tmp, cat, name, domain, arms, render):
    src = render(arms)
    want = predict_match(domain, arms)
    got, detail = run_check(tmp, src)
    check(cat, name, got == want,
          f"predict={'accept' if want else 'reject'} got={'accept' if got else 'reject'} src={src!r} {detail}")

def main():
    with tempfile.TemporaryDirectory(dir=ROOT) as d:
        tmp = Path(d)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))

        # ---- enum domain {0,1,2}: exhaustive iff all covered
        enum_syntax = {
            ("lit", 0): "E.A", ("lit", 1): "E.B", ("lit", 2): "E.C",
            ("or", ("lit", 0), ("lit", 1)): "E.A | E.B",
            ("or", ("lit", 1), ("lit", 2)): "E.B | E.C",
            ("wild",): "_", ("bind",): "x", ("default",): "default",
            ("guard", ("lit", 0)): "E.A if false",
            ("guard", ("bind",)): "x if false",
        }
        def enum_pat(p):
            return ("wild",) if p == ("default",) else p
        def render_enum(arms):
            body = ", ".join(f"{enum_syntax[a]}: {i+1}"
                             for i, a in enumerate(arms))
            return f"enum E {{ A, B, C }}\nprint(match(E.B, {body}));"
        pool = list(enum_syntax)
        cases = list(itertools.product(pool, repeat=2))
        cases += [c for i, c in enumerate(itertools.product(pool, repeat=3))
                  if i % 3 == 0]
        for arms in cases:
            diff_match(tmp, "enum", str(arms), [0, 1, 2],
                       [enum_pat(a) for a in arms],
                       lambda a, arms=arms: render_enum(arms))

        # ---- bool domain {0,1}
        bool_syntax = {
            ("lit", 1): "true", ("lit", 0): "false",
            ("wild",): "_", ("default",): "default",
            ("guard", ("lit", 1)): "true if false",
            ("bind",): "x",
        }
        def render_bool(arms):
            body = ", ".join(f"{bool_syntax[a]}: {i+1}"
                             for i, a in enumerate(arms))
            return f"print(match(true, {body}));"
        pool = list(bool_syntax)
        cases = list(itertools.product(pool, repeat=2))
        cases += list(itertools.product(pool, repeat=3))
        for arms in cases:
            diff_match(tmp, "bool", str(arms), [0, 1],
                       [enum_pat(a) for a in arms],
                       lambda a, arms=arms: render_bool(arms))

        # ---- integer domain: catch-all required
        int_syntax = {
            ("lit", 0): "0", ("lit", 1): "1", ("lit", 2): "2",
            ("range", 0, 2): "0..2", ("range", 1, 3): "1..3",
            ("range", -2, 0): "-2..0",
            ("or", ("lit", 0), ("lit", 2)): "0 | 2",
            ("wild",): "_", ("bind",): "x", ("default",): "default",
            ("guard", ("lit", 1)): "1 if false",
            ("guard", ("bind",)): "x if x > 0",
        }
        def render_int(arms):
            body = ", ".join(f"{int_syntax[a]}: {i+1}"
                             for i, a in enumerate(arms))
            return f"print(match(1, {body}));"
        pool = list(int_syntax)
        cases = list(itertools.product(pool, repeat=2))
        rng = random.Random(20261228)
        cases += [tuple(rng.choice(pool) for _ in range(3))
                  for _ in range(160)]
        cases += [tuple(rng.choice(pool) for _ in range(4))
                  for _ in range(80)]
        for arms in cases:
            diff_match(tmp, "int", str(arms), None,
                       [enum_pat(a) for a in arms],
                       lambda a, arms=arms: render_int(arms))
        # empty ranges: model rejects, checker rejects
        for lo, hi in [(5, 5), (5, 3), (0, 0), (-1, -1)]:
            arms = [("range", lo, hi), ("wild",)]
            src = f"print(match(1, {lo}..{hi}: 1, default: 2));"
            got, detail = run_check(tmp, src)
            check("int", f"empty range {lo}..{hi}",
                  got == predict_match(None, arms) == False, detail)

        # ---- coherence: duplicate impl / arity / bounds / neg
        S = 'import "std/sync.nx";\n'
        B = "function send_it<T:Send>(_x:T):void { print(1); }\n"
        markers = [0, 1]  # Send=0, Sync=1 in the model
        for k in (1, 2, 3):
            src = (S + "struct Box<T> { v:T; }\n" +
                   "unsafe impl<T:Send> Send for Box<T>;\n" * k +
                   "print(1);")
            got, detail = run_check(tmp, src)
            want = coherentb([(0, 7)] * k)
            check("coherence", f"dup Send impl x{k}", got == want, detail)
        for tr, bound in [("Send", "Send"), ("Sync", "Sync")]:
            src = (S + "struct Box<T> { v:T; }\n"
                   "unsafe impl<T:Send> Send for Box<T>;\n"
                   f"unsafe impl<T:{bound}> {tr} for Box<T>;\nprint(1);")
            got, detail = run_check(tmp, src)
            want = coherentb([(0, 7), (0 if tr == "Send" else 1, 7)])
            check("coherence", f"Send+{tr} impl", got == want, detail)
        for params, arity in [("T", 1), ("T,U", 2)]:
            src = (S + "struct Pair<T,U> { a:T; b:U; }\n"
                   f"unsafe impl<{params}:Send> Send for Pair<{params}>;\n"
                   "print(1);")
            got, detail = run_check(tmp, src)
            want = impl_wfb(markers, arity, 2, [0])
            check("coherence", f"Pair impl arity {arity}",
                  got == want, detail)
        for bound, bid in [("Send", 0), ("Sync", 1), ("Numeric", 9)]:
            src = (S + "struct Box<T> { v:T; }\n"
                   f"unsafe impl<T:{bound}> Send for Box<T>;\nprint(1);")
            got, detail = run_check(tmp, src)
            want = impl_wfb(markers, 1, 1, [bid])
            check("coherence", f"impl bound {bound}", got == want, detail)
        src = S + "struct Box<T> { v:T; }\nunsafe impl<T> Send for Box<T>;\nprint(1);"
        got, detail = run_check(tmp, src)
        check("coherence", "impl no bound", got == impl_wfb(markers, 1, 1, []),
              detail)
        for k in (1, 2):
            src = "enum E { A, B }\n" + "impl !Send for E;\n" * k + "print(1);"
            got, detail = run_check(tmp, src)
            check("coherence", f"neg impl x{k}",
                  got == coherentb([(0, 3)] * k), detail)
        # negative impl blocks dispatch/use; positive allows it
        src = B + "enum E { A, B }\nimpl !Send for E;\nsend_it<E>(E.A);"
        got, detail = run_check(tmp, src)
        check("coherence", "neg impl blocks send", got == False, detail)
        src = B + "enum E { A, B }\nsend_it<E>(E.A);"
        got, detail = run_check(tmp, src)
        check("coherence", "no neg impl send ok", got == True, detail)
        for name, src, want in [
            ("namespace dup",
             "interface Foo { function f():int; }\nstruct Foo { x:int; }\nprint(1);",
             False),
            ("implements unknown",
             "struct Box<T> implements Missing { v:T; }\nprint(1);", False),
            ("implements dup",
             "interface Read { function read():int; }\n"
             "struct Box<T> implements Read, Read { v:T; }\nprint(1);", False),
            ("duplicate impl param",
             S + "struct Pair<T,U> { a:T; b:U; }\n"
             "unsafe impl<U,T,T> Send for Pair<U,T>;\nprint(1);", False),
        ]:
            got, detail = run_check(tmp, src)
            check("coherence", name, got == want, detail)

        # ---- runtime first-match semantics (build + run)
        runtime = [
            # (arms, guard values per arm, subject, syntax arms)
            ([("range", 0, 5), ("range", 5, 10), ("wild",)],
             [True] * 3, [0, 4, 5, 9, 10, -1],
             ["0..5", "5..10", "default"]),
            ([("or", ("lit", 1), ("lit", 2)), ("lit", 3), ("wild",)],
             [True] * 3, [1, 2, 3, 4], ["1 | 2", "3", "default"]),
            ([("guard", ("bind",)), ("bind",)],
             [None, True], [7, -7], ["x if x > 0", "x"]),
            ([("guard", ("lit", 1)), ("lit", 1), ("wild",)],
             [False, True, True], [1, 2], ["1 if false", "1", "default"]),
        ]
        for arms, guards, subjects, syntax in runtime:
            for subj in subjects:
                gv = [subj > 0 if g is None else g for g in guards]
                want_idx = next(i for i, a in enumerate(arms)
                                if matchb(a, subj, gv[i]))
                body = ", ".join(f"{s}: {i+1}" for i, s in enumerate(syntax))
                src = f"print(match({subj}, {body}));"
                res, detail = build_run(tmp, src)
                check("runtime", src, res == (0, f"{want_idx+1}\n"),
                      f"got {res} want arm {want_idx+1} {detail}")
        # binder binds the subject
        res, detail = build_run(tmp, "print(match(7, 1: 10, x: x + 1));")
        check("runtime", "binder value", res == (0, "8\n"), f"{res} {detail}")

        # ---- refinement narrowing (build + run / trap / IR)
        narrow = [
            ("guard holds", "let v:int[]=alloc(3);v[1]=20;let i=1;\n"
             "if i>=0 && i<len(v) { print(v[i]); } else { print(7); }",
             (0, "20\n")),
            ("guard fails else", "let v:int[]=alloc(3);v[1]=20;let i=9;\n"
             "if i>=0 && i<len(v) { print(v[i]); } else { print(7); }",
             (0, "7\n")),
            ("negative index else", "let v:int[]=alloc(3);let i=-1;\n"
             "if i>=0 && i<len(v) { print(v[i]); } else { print(7); }",
             (0, "7\n")),
            ("boundary len else", "let v:int[]=alloc(3);let i=3;\n"
             "if i>=0 && i<len(v) { print(v[i]); } else { print(7); }",
             (0, "7\n")),
            ("mutate index traps", "let v:int[]=alloc(3);let i=1;\n"
             "if i<len(v) { i=9; print(v[i]); }\nprint(0);", (101, "")),
            ("assert no fact traps", "let v:int[]=alloc(3);let i=9;\n"
             "assert(i<len(v));\nprint(v[i]);", (101, "")),
            ("unguarded oob traps", "let v:int[]=alloc(3);let i=9;\n"
             "print(v[i]);", (101, "")),
        ]
        for name, src, want in narrow:
            res, detail = build_run(tmp, src)
            ok = res is not None and res[0] == want[0] and \
                (want[0] == 101 or res[1] == want[1])
            check("narrowing", name, ok, f"got {res} want {want} {detail}")
        srcp = tmp / "n.nx"
        srcp.write_text("let v:int[]=alloc(3);v[1]=20;let i=1;\n"
                        "if i>=0 && i<len(v) { print(v[i]); }\n")
        ir1 = subprocess.run([FRONTEND, "ir", str(srcp)], capture_output=True,
                             text=True, cwd=ROOT).stdout
        srcp.write_text("let v:int[]=alloc(3);v[1]=20;let i=1;\n"
                        "assert(i<len(v));\nprint(v[i]);\n")
        ir2 = subprocess.run([FRONTEND, "ir", str(srcp)], capture_output=True,
                             text=True, cwd=ROOT).stdout
        check("narrowing", "IR guard elided",
              ir1.count("icmp uge") < ir2.count("icmp uge"),
              f"if={ir1.count('icmp uge')} assert={ir2.count('icmp uge')}")

    for cat in sorted(by_cat):
        ok, total = by_cat[cat]
        print(f"item25b {cat}: {ok}/{total}")
    print(f"item25b_checker: {checks - len(failures)}/{checks} passed")
    for f in failures[:40]:
        print("FAIL", f)
    return 1 if failures else 0

if __name__ == "__main__":
    sys.exit(main())
