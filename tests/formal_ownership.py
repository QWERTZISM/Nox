#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Formal ownership core (0.102): machine-checked model + the
model connected to the implementation.

Three layers, honestly labelled (formal/README.md):
1. Proof check: formal/*.smt2 through z3 (tools/formal_check.py);
   theorem negations must be unsat, consistency checks sat.
   Skipped (counted) only when no z3 is obtainable on the box.
   A negative control mutates the model and must be caught.
2. Exhaustive model check: a Python mirror of the SMT transition
   system, BFS over every reachable state (shared borrows and defer count bounded
   at 2), invariant + safety properties asserted everywhere.
3. Conformance: generated programs (every operation sequence up
   to length 3, plus seeded length-6 sequences) whose verdict is
   predicted by the model, compiled with the real frontend;
   accepted programs run and must destroy the resource exactly
   once.  Plus fixed templates for closure escape, fiber spawn,
   Send/Sync boundaries, and defer/destructor order.
This proves properties of the model and tests model/compiler
agreement on generated programs.  It is NOT a proof of the
compiler.  Frontend-only surface (SEMANTICS S6.20).
"""
import itertools, os, random, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = os.environ.get("NXC", str(ROOT / "nxc-self"))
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

# ---------- layer 1: SMT proof check + negative control ----------
def proof_layer():
    r = subprocess.run([sys.executable, str(ROOT / "tools/formal_check.py")],
                       capture_output=True, text=True, timeout=600)
    if r.returncode == 3:
        skip("smt proof check", "no z3 on this box; proof NOT checked")
        return
    check("smt proof check", r.returncode == 0,
          (r.stdout + r.stderr)[-500:])
    # negative control: weakening BorrowMutBegin to allow a live
    # shared borrow must turn a theorem sat (checker catches it)
    sys.path.insert(0, str(ROOT / "tools"))
    import formal_check
    z3 = formal_check.find_z3()
    src = (ROOT / "formal/ownership.smt2").read_text()
    mutant = src.replace(
        "(and (= op 5) (= st 0) (= shared 0) (= mutb 0)",
        "(and (= op 5) (= st 0) (= mutb 0)", 1)
    check("negative control mutation applied", mutant != src)
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "mutant.smt2"; p.write_text(mutant)
        q = subprocess.run([z3, str(p)], capture_output=True,
                           text=True, timeout=300)
        got = [ln.strip() for ln in q.stdout.splitlines() if ln.strip()]
        check("negative control caught (aliasing mutant is sat)",
              got != formal_check.EXPECTED["formal/ownership.smt2"]
              and "sat" in got[2:], str(got))

# ---------- layer 2: exhaustive BFS mirror of the SMT model ------
# state: (st, shared, mutb, cb, cm, cleanup, oblig, escaped,
#         dreg, dran, phase); send/sync fixed per run
def transitions(s, send, sync):
    st, sh, m, cb, cm, cl, ob, esc, dr, dn, ph = s
    out = []
    def add(op, **kw):
        v = dict(st=st, sh=sh, m=m, cb=cb, cm=cm, cl=cl, ob=ob,
                 esc=esc, dr=dr, dn=dn, ph=ph)
        v.update(kw)
        out.append((op, (v["st"], v["sh"], v["m"], v["cb"], v["cm"],
                         v["cl"], v["ob"], v["esc"], v["dr"],
                         v["dn"], v["ph"])))
    if st == 0 and m == 0 and ph == 0: add(0)                    # Use
    if st == 0 and sh == 0 and m == 0 and ph == 0: add(1, st=1)  # Move
    if st == 0 and sh == 0 and m == 0 and ph == 0:
        add(2, st=2, cl=cl + 1, ob=False)                        # Drop
    if st == 0 and m == 0 and ph == 0 and sh < 2: add(3, sh=sh + 1)  # Borrow+ (bounded)
    if st == 0 and sh > 0 and ph == 0 and (not cb or sh >= 2):
        add(4, sh=sh - 1)                                        # Borrow-
    if st == 0 and sh == 0 and m == 0 and ph == 0: add(5, m=1)   # Mut+
    if st == 0 and m == 1 and not cm and ph == 0: add(6, m=0)    # Mut-
    if ph == 0 and sh == 0 and m == 0: add(7, dn=dr, ph=1)       # ExitDef
    if ph == 1:
        if st == 0: add(8, st=3, cl=cl + 1, ob=False, ph=2)
        else: add(8, ph=2)                                       # ExitDtor
    if st == 0 and sh == 0 and m == 0 and ph == 0: add(9, st=1)  # CapMove
    if st == 0 and m == 0 and not cb and not cm and ph == 0 and sh < 2:
        add(10, sh=sh + 1, cb=True)                              # CapBorrow
    if st == 0 and sh == 0 and m == 0 and not cb and not cm and ph == 0:
        add(11, m=1, cm=True)                                    # CapMut
    if ph == 0 and (cb or cm or (st == 1 and ob)):
        kw = dict(cb=False, cm=False)
        if cb: kw["sh"] = sh - 1
        if cm: kw["m"] = 0
        if st == 1 and ob: kw.update(cl=cl + 1, ob=False)
        add(12, **kw)                                             # ClosureDrop
    if not cb and not cm and ph == 0: add(13)                    # EscapeNamed
    if not cb and not cm and ph == 0: add(14)                    # SpawnBorrow
    if st == 0 and sh == 0 and m == 0 and send and ph == 0:
        add(15, st=1)                                            # SpawnMove
    if ph == 0 and dr < 2: add(16, dr=dr + 1)                    # DeferReg (bounded)
    if st == 0 and m == 0 and sync and ph == 0: add(17)          # Share
    if st == 1 and ob: add(18, cl=cl + 1, ob=False)              # TaskEnd
    # op 19 Copy: no transition, by design
    return out

def invariant(s):
    st, sh, m, cb, cm, cl, ob, esc, dr, dn, ph = s
    return (0 <= st <= 3 and sh >= 0 and m in (0, 1)
            and not (m == 1 and sh > 0)
            and (st == 0 or (sh == 0 and m == 0 and not cb and not cm))
            and (not cb or sh >= 1) and (not cm or m == 1)
            and not (cb and cm) and cl in (0, 1) and ob == (cl == 0)
            and (cl == 0 or st in (1, 2, 3))
            and (st not in (2, 3) or cl == 1) and not esc
            and 0 <= dn <= dr and 0 <= ph <= 2
            and (ph != 0 or dn == 0) and (ph < 1 or dn == dr)
            and (ph < 1 or (sh == 0 and m == 0 and not cb and not cm)))

def bfs_layer():
    total_states = total_trans = 0
    violations = []
    def viol(cond, what, s, op=None, t=None):
        if not cond:
            violations.append(f"{what} s={s} op={op} t={t}")
    for send in (False, True):
        for sync in (False, True):
            init = (0, 0, 0, False, False, 0, True, False, 0, 0, 0)
            seen = {init}; frontier = [init]
            while frontier:
                nxt = []
                for s in frontier:
                    viol(invariant(s), "invariant", s)
                    for op, t in transitions(s, send, sync):
                        total_trans += 1
                        viol(op != 0 or (s[0] == 0 and s[2] == 0),
                             "use-after-move", s, op, t)
                        viol(not (t[2] == 1 and t[1] > 0) and t[2] <= 1,
                             "aliasing mut", s, op, t)
                        viol(t[5] <= 1, "cleanup at most once", s, op, t)
                        viol(not t[7], "borrow escape", s, op, t)
                        viol(op not in (13, 14) or not (s[3] or s[4]),
                             "escape with borrow capture", s, op, t)
                        viol(op not in (1, 2, 9, 15)
                             or (s[1] == 0 and s[2] == 0),
                             "borrowed move/drop/spawn", s, op, t)
                        viol(op != 15 or send, "spawn w/o Send", s, op, t)
                        viol(op != 17 or sync, "share w/o Sync", s, op, t)
                        viol(op != 8 or (s[10] == 1 and s[9] == s[8]),
                             "destructor before defers", s, op, t)
                        if t not in seen:
                            seen.add(t); nxt.append(t)
                frontier = nxt
            total_states += len(seen)
            for s in seen:
                if s[6] and s[5] == 0:
                    reach = {s}; fr = [s]; found = False
                    while fr and not found:
                        nf = []
                        for x in fr:
                            if x[5] == 1: found = True; break
                            for _, y in transitions(x, send, sync):
                                if y not in reach:
                                    reach.add(y); nf.append(y)
                        fr = nf
                    viol(found, "cleanup unreachable", s)
    check(f"bfs exhaustive ({total_states} states, "
          f"{total_trans} transitions, send/sync x4, "
          f"shared<=2, dreg<=2)", not violations,
          "; ".join(violations[:5]))
    print(f"formal_ownership bfs: {total_states} states, "
          f"{total_trans} transitions, {len(violations)} violations")

# ---------- layer 3: conformance vs the real compiler ------------
TICKET = ('class Ticket { public let id:int;'
          ' public constructor(i:int){self.id=i;}'
          ' destructor(){print("D",self.id);}'
          ' public const function read():int { return self.id; } }\n')

def build(tmp, src):
    p = tmp / "t.nx"; p.write_text(src)
    exe = tmp / "tbin"
    if exe.exists(): exe.unlink()
    r = subprocess.run([FRONTEND, "build", str(p), "-O2", "-o", str(exe)],
                       capture_output=True, text=True, timeout=120,
                       cwd=ROOT)
    return r, exe

def verdict(tmp, name, src, accept, stdout=None):
    r, exe = build(tmp, src)
    if accept:
        if r.returncode != 0:
            check(name, False,
                  f"model accepts, compiler rejects: "
                  f"{(r.stdout + r.stderr)[-300:]}")
            return
        q = subprocess.run([str(exe)], capture_output=True,
                           text=True, timeout=30)
        ok = q.returncode == 0
        if stdout is not None:
            ok = ok and q.stdout == stdout
        check(name, ok, f"rc={q.returncode} out={q.stdout!r} "
                        f"want {stdout!r}")
    else:
        check(name, r.returncode != 0,
              f"model rejects, compiler accepts: {src[:200]}")

# generated straight-line sequences over one binding; the model
# state between statements is Owned / Moved / Dropped (borrows
# and closure captures are scoped inside one statement here;
# live-capture interactions are the fixed templates below)
OPS = ["use", "move", "drop", "borrow", "borrow_mut",
       "cap_borrow", "cap_move", "defer"]
def op_src(op, i):
    return {
        "use": "print(t.read());",
        "move": f"let u{i}=move t; print(u{i}.read());",
        "drop": "drop(t);",
        "borrow": "borrow t as v { print(v.read()); }",
        "borrow_mut": "borrow_mut t as v { print(v.read()); }",
        "cap_borrow": (f"let f{i}=closure [borrow t:Ticket] "
                       f"():int {{ return t.read(); }}; "
                       f"print(f{i}()); drop(f{i});"),
        "cap_move": (f"let f{i}=closure once [move t:Ticket] "
                     f"():void {{ print(t.read()); }}; f{i}();"),
        "defer": "defer print(9);",
    }[op]

def model_accept(seq):
    state = "owned"
    for op in seq:
        if op == "defer":
            continue
        if state != "owned":
            return False
        if op in ("move", "cap_move"):
            state = "moved"
        elif op == "drop":
            state = "dropped"
    return True

def conformance_layer(tmp):
    seqs = []
    for n in (1, 2, 3):
        seqs += list(itertools.product(OPS, repeat=n))
    rng = random.Random(102)
    seqs += [tuple(rng.choice(OPS) for _ in range(6))
             for _ in range(60)]
    for seq in seqs:
        src = TICKET + "let t=Ticket(1);\n" + "\n".join(
            op_src(op, i) for i, op in enumerate(seq)) + "\n"
        accept = model_accept(seq)
        r, exe = build(tmp, src)
        name = "conformance " + ",".join(seq)
        if accept and r.returncode != 0:
            check(name, False, "model accepts, compiler rejects: "
                  + (r.stdout + r.stderr)[-300:])
        elif not accept and r.returncode == 0:
            check(name, False, "model rejects, compiler accepts")
        elif accept:
            q = subprocess.run([str(exe)], capture_output=True,
                               text=True, timeout=30)
            # cleanup exactly once, observed at runtime
            check(name, q.returncode == 0
                  and q.stdout.count("D 1") == 1,
                  f"rc={q.returncode} out={q.stdout!r}")
        else:
            check(name, True)
    print(f"formal_ownership conformance: {len(seqs)} generated "
          f"programs")

def template_layer(tmp):
    pre = 'import "std/async.nx";\nimport "std/sync.nx";\n' + TICKET
    cases = [
        # closure capture interactions (live capture)
        ("cap borrow blocks move",
         TICKET + "let t=Ticket(1); let f=closure [borrow t:Ticket]"
         " ():int { return t.read(); }; let u=move t; print(f());",
         False, None),
        ("cap borrow blocks drop",
         TICKET + "let t=Ticket(1); let f=closure [borrow t:Ticket]"
         " ():int { return t.read(); }; drop(t); print(f());",
         False, None),
        ("cap borrow_mut blocks owner use",
         TICKET + "let t=Ticket(1); let f=closure [borrow_mut t:Ticket]"
         " ():int { return t.read(); }; print(t.read()); print(f());",
         False, None),
        ("cap borrow_mut then drop closure frees owner",
         TICKET + "let t=Ticket(1); let f=closure [borrow_mut t:Ticket]"
         " ():int { return t.read(); }; print(f()); drop(f);"
         " print(t.read());",
         True, "1\n1\nD 1\n"),
        ("borrow capture escape to named type",
         "closure Job():void;\n" + TICKET +
         "let t=Ticket(1); let f:Job=closure [borrow t:Ticket]"
         " ():void { print(t.read()); }; f();",
         False, None),
        ("copy of move-only",
         TICKET + "let t=Ticket(1); let u=t; print(u.read());",
         False, None),
        ("nested shared borrows",
         TICKET + "let t=Ticket(1); borrow t as a { borrow t as b"
         " { print(a.read()+b.read()); } }",
         True, "2\nD 1\n"),
        ("shared then mut borrow aliases",
         TICKET + "let t=Ticket(1); borrow t as a { borrow_mut t as b"
         " { print(b.read()); } }",
         False, None),
        ("mut then shared borrow aliases (0.117 group join)",
         TICKET + "let t=Ticket(1); borrow_mut t as a { borrow t as b"
         " { print(b.read()); } }",
         True, "1\nD 1\n"),
        ("owner use under mut borrow",
         TICKET + "let t=Ticket(1); borrow_mut t as a"
         " { print(t.read()); }",
         False, None),
        # fiber escape / Send boundary
        ("spawn move Send ok",
         pre + "let rt=AsyncRuntime(); let t=Ticket(1);"
         " let h=rt.spawn(closure once [move t:Ticket] ():void"
         " { print(t.read()); }); print(rt.run());",
         True, "1\nD 1\n0\n"),
        ("spawn borrow capture escape",
         pre + "let rt=AsyncRuntime(); let t=Ticket(1);"
         " let h=rt.spawn(closure once [borrow t:Ticket] ():void"
         " { print(t.read()); }); print(rt.run());",
         False, None),
        ("spawn Rc not Send",
         pre + "let rt=AsyncRuntime(); let rc=Rc<long long>.new(3);"
         " let h=rt.spawn(closure once [move rc:Rc<long long>]"
         " ():void { print(rc.get()); }); print(rt.run());",
         False, None),
        ("spawn legacy string not Send",
         pre + 'let rt=AsyncRuntime(); let s="hi";'
         " let h=rt.spawn(closure once [copy s:string] ():void"
         " { print(s); }); print(rt.run());",
         False, None),
        ("spawn record with Rc field not Send",
         pre + "struct Wrap { rc:Rc<long long>; }"
         " let rt=AsyncRuntime(); let w=Wrap(Rc<long long>.new(3));"
         " let h=rt.spawn(closure once [move w:Wrap] ():void"
         " { print(w.rc.get()); }); print(rt.run());",
         False, None),
        # defer/destructor order + exactly once on exit paths
        ("defer LIFO then destructors newest-first",
         TICKET + "function f():void { let a=Ticket(1);"
         " let b=Ticket(2); defer print(8); defer print(9);"
         " print(0); } f();",
         True, "0\n9\n8\nD 2\nD 1\n"),
        ("cleanup on return path",
         TICKET + "function f():void { let a=Ticket(1);"
         " defer print(8); return; } f(); print(0);",
         True, "8\nD 1\n0\n"),
        ("cleanup on break path exactly once",
         TICKET + "for i in range(0,3) { let a=Ticket((int)i);"
         " if i==1 { break; } print(7); } print(0);",
         True, "7\nD 0\nD 1\n0\n"),
        ("moved binding not re-cleaned at scope exit",
         TICKET + "function f():Ticket { let t=Ticket(5);"
         " return move t; } let u=f(); print(u.read());",
         True, "5\nD 5\n"),
        ("dropped binding not re-cleaned at scope exit",
         TICKET + "let t=Ticket(1); drop(t); print(0);",
         True, "D 1\n0\n"),
    ]
    for name, src, accept, stdout in cases:
        verdict(tmp, "template " + name, src, accept, stdout)

def main():
    proof_layer()
    bfs_layer()
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))
        conformance_layer(tmp)
        template_layer(tmp)
    for s in skipped:
        print(f"SKIP {s}")
    if failures:
        for f in failures[:40]:
            print(f"FAIL {f}")
        print(f"formal_ownership: {checks - len(failures)}/{checks} "
              f"passed, {len(skipped)} skipped")
        return 1
    print(f"formal_ownership: {checks} PASS, {len(skipped)} skipped")
    return 0

if __name__ == "__main__":
    sys.exit(main())
