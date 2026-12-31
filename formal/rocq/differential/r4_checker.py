#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""R4 verified translation-validation checker harness.

Two layers, labelled honestly:

1. Model layer (proved checker): seeded generated source
   expressions/programs over the R1+R2 subset are lowered by
   the Coq model lowering (lower_expr/lower_prog) and checked
   by the Coq checker (check_expr/check_prog) whose soundness
   is proved in theories/TranslationValidation.v
   (check_prog_sound).  Verdicts and observable outcomes are
   computed by Coq vm_compute, never reimplemented in Python:
   Python only generates terms.  Mutant target programs
   (wrapping arithmetic, dropped bounds check, swallowed
   panic, dropped/FIFO cleanup) are produced by scaffolding
   functions in the generated Coq file and must all be
   rejected by the proved checker.  Bounds-elision trials
   check acceptance exactly under the literal in-range
   precondition.

2. Real-IR layer (shape correspondence, NOT proof): the same
   style of subset programs are emitted as Nox source, the
   real frontend IR is obtained from `nxc-self ir`, and a
   textual shape check verifies per-site lowering shape:
   every +,-,* site is an llvm.s{add,sub,mul}.with.overflow
   .i32 call, every /,% site is sdiv/srem, panic branches
   and nix.panic calls match the trapping-site count.
   Mutants injected into the real IR text (wrapping add,
   dropped panic branch, swallowed panic call) must be
   rejected by the shape check.  This connects the model
   lowering to the real frontend at shape level only; it is
   not a proof about LLVM IR semantics and the shape checker
   itself is unproved Python.  See THEOREMS.md R4.

Usage: r4_checker.py [--seed N] [--scale F] [--out results.json]
Exit 0 iff all expectations met and negative control caught.
"""
import argparse, json, os, random, re, shutil, subprocess, sys
import tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]          # work/
ROCQ = Path(__file__).resolve().parents[1]          # formal/rocq
NX = ROOT / "nxc-self"
COQC_CANDIDATES = [os.environ.get("NIX_COQC", ""),
                   shutil.which("coqc") or "",
                   str(Path.home() / "workspace/toolchains/coq-8.18/coqc")]
I32 = [-2147483648, -100000, -46341, -1000, -7, -3, -1, 0, 1, 2,
       3, 7, 10, 100, 46340, 46341, 100000, 2147483647]
SMALL = list(range(-20, 21))

# ---------------- generation (terms only) ----------------
class Gen:
    def __init__(self, rng):
        self.r = rng
        self.cov = {}
    def hit(self, k):
        self.cov[k] = self.cov.get(k, 0) + 1
    def lit(self):
        self.hit("ELit")
        return ("lit", self.r.choice(I32 if self.r.random() < .4
                                      else SMALL))
    def int_expr(self, depth, vars=()):
        r = self.r
        if depth <= 0 or r.random() < .3:
            if vars and r.random() < .5:
                self.hit("EVar"); return ("var", r.choice(vars))
            return self.lit()
        k = r.choice(["add", "sub", "mul", "div", "rem", "neg",
                      "index"])
        self.hit("E" + k.capitalize())
        if k == "neg":
            return ("neg", self.int_expr(depth - 1, vars))
        if k == "index":
            xs = [r.choice(SMALL) for _ in range(r.randint(1, 5))]
            return ("index", xs, self.int_expr(depth - 1, vars))
        return (k, self.int_expr(depth - 1, vars),
                self.int_expr(depth - 1, vars))
    def expr(self, depth, vars=()):
        r = self.r
        k = r.random()
        if k < .65:
            return self.int_expr(depth, vars)
        if k < .8:
            self.hit("ELt/EEq")
            return (r.choice(["lt", "eq"]),
                    self.int_expr(depth - 1, vars),
                    self.int_expr(depth - 1, vars))
        if k < .9:
            self.hit("EOk/EErr")
            return (r.choice(["ok", "err"]),
                    self.int_expr(depth - 1, vars))
        self.hit("EBool")
        return ("bool", r.random() < .5)
    def stmt_prog(self):
        """Terminating statement program over vars 0,1,2."""
        r = self.r
        prog = [("let", 0, self.int_expr(2)),
                ("let", 1, self.int_expr(2))]
        for _ in range(r.randint(2, 5)):
            k = r.choice(["print", "assign", "block", "if",
                          "while", "letresult", "panic_if"])
            self.hit("S" + k)
            if k == "print":
                prog.append(("print", self.int_expr(3, (0, 1))))
            elif k == "assign":
                prog.append(("assign", r.choice([0, 1]),
                             self.int_expr(3, (0, 1))))
            elif k == "block":
                body = [("defer", r.randint(1, 9)),
                        ("print", self.int_expr(2, (0, 1))),
                        ("defer", r.randint(10, 19))]
                if r.random() < .5:
                    body.append(("block",
                                 [("defer", r.randint(20, 29)),
                                  ("print",
                                   self.int_expr(1, (0, 1)))]))
                prog.append(("block", body))
            elif k == "if":
                prog.append(("if",
                             ("lt", ("var", 0), ("var", 1)),
                             [("print", self.int_expr(2, (0, 1)))],
                             [("block",
                               [("defer", r.randint(1, 9)),
                                ("print",
                                 self.int_expr(2, (0, 1)))])]))
            elif k == "while":
                prog.append(("let", 2, ("lit", 0)))
                prog.append(("while",
                             ("lt", ("var", 2),
                              ("lit", r.randint(1, 6))),
                             [("assign", 0,
                               ("add", ("var", 0), ("var", 2))),
                              ("assign", 2,
                               ("add", ("var", 2), ("lit", 1)))]))
                prog.append(("print", ("var", 0)))
            elif k == "letresult":
                prog.append(("block",
                             [("letresult", 3,
                               ("ok", self.int_expr(1, (0, 1)))),
                              ("check", 3),
                              ("print", self.int_expr(1, (0, 1)))]))
            else:  # panic_if: conditional explicit panic
                prog.append(("if",
                             ("eq", ("var", 0), ("lit", 12345)),
                             [("panic",)],
                             [("print", ("var", 1))]))
        return prog

def expr_mutatable(e):
    if e[0] in ("add", "sub", "mul", "index"):
        return True
    return any(isinstance(x, tuple) and expr_mutatable(x)
               for x in e[1:])
def expr_has(e, kinds):
    if e[0] in kinds:
        return True
    return any(isinstance(x, tuple) and expr_has(x, kinds)
               for x in e[1:])
def stmt_mutatable(p, expr_kinds=("add", "sub", "mul", "index")):
    for s in p:
        if s[0] in ("block", "panic"):
            return True
        for x in s[1:]:
            if isinstance(x, tuple) and expr_has(x, expr_kinds):
                return True
            if isinstance(x, list) and stmt_mutatable(x, expr_kinds):
                return True
    return False

# ---------------- Coq term emission ----------------
def z(n):
    return f"({n})" if n < 0 else str(n)
def coq_expr(e):
    k = e[0]
    if k == "lit": return f"(ELit {z(e[1])})"
    if k == "bool": return f"(EBool {'true' if e[1] else 'false'})"
    if k == "var": return f"(EVar {e[1]}%nat)"
    if k == "neg": return f"(ENeg {coq_expr(e[1])})"
    if k == "index":
        xs = "; ".join(z(x) for x in e[1])
        return f"(EIndex [{xs}] {coq_expr(e[2])})"
    if k in ("ok", "err"):
        return f"({'EOk' if k == 'ok' else 'EErr'} {coq_expr(e[1])})"
    op = {"add": "EAdd", "sub": "ESub", "mul": "EMul",
          "div": "EDiv", "rem": "ERem", "lt": "ELt",
          "eq": "EEq"}[k]
    return f"({op} {coq_expr(e[1])} {coq_expr(e[2])})"
def coq_stmt(s):
    k = s[0]
    if k == "let": return f"(SLet {s[1]}%nat {coq_expr(s[2])})"
    if k == "assign":
        return f"(SAssign {s[1]}%nat {coq_expr(s[2])})"
    if k == "print": return f"(SPrint {coq_expr(s[1])})"
    if k == "if":
        return (f"(SIf {coq_expr(s[1])} {coq_stmts(s[2])} "
                f"{coq_stmts(s[3])})")
    if k == "while":
        return f"(SWhile {coq_expr(s[1])} {coq_stmts(s[2])})"
    if k == "defer": return f"(SDefer {s[1]}%nat)"
    if k == "block": return f"(SBlock {coq_stmts(s[1])})"
    if k == "letresult":
        return f"(SLetResult {s[1]}%nat {coq_expr(s[2])})"
    if k == "check": return f"(SCheck {s[1]}%nat)"
    if k == "panic": return "SPanic"
    raise ValueError(k)
def coq_stmts(ss):
    return "[" + "; ".join(coq_stmt(s) for s in ss) + "]"

MUTANT_DEFS = """
(* Harness scaffolding only: mutant target constructors.
   Verdicts below are computed by the proved checker. *)
Fixpoint mut_expr (t : texpr) : texpr :=
  match t with
  | TAdd a b => TWAdd (mut_expr a) (mut_expr b)
  | TSub a b => TWSub (mut_expr a) (mut_expr b)
  | TMul a b => TWMul (mut_expr a) (mut_expr b)
  | TDiv a b => TDiv (mut_expr a) (mut_expr b)
  | TRem a b => TRem (mut_expr a) (mut_expr b)
  | TNeg a => TNeg (mut_expr a)
  | TLt a b => TLt (mut_expr a) (mut_expr b)
  | TEq a b => TEq (mut_expr a) (mut_expr b)
  | TIndex xs i => TIndexUnchecked xs (mut_expr i)
  | TOk a => TOk (mut_expr a)
  | TErr a => TErr (mut_expr a)
  | other => other
  end.
Fixpoint mut2_expr (t : texpr) : texpr :=
  match t with
  | TAdd a b => TAddSwallow (mut2_expr a) (mut2_expr b)
  | TSub a b => TSub (mut2_expr a) (mut2_expr b)
  | TMul a b => TMul (mut2_expr a) (mut2_expr b)
  | TDiv a b => TDiv (mut2_expr a) (mut2_expr b)
  | TRem a b => TRem (mut2_expr a) (mut2_expr b)
  | TNeg a => TNeg (mut2_expr a)
  | TLt a b => TLt (mut2_expr a) (mut2_expr b)
  | TEq a b => TEq (mut2_expr a) (mut2_expr b)
  | TIndex xs i => TIndex xs (mut2_expr i)
  | TOk a => TOk (mut2_expr a)
  | TErr a => TErr (mut2_expr a)
  | other => other
  end.
Fixpoint mut_stmt (t : tstmt) {struct t} : tstmt :=
  let ml := fix ml (q : list tstmt) : list tstmt :=
    match q with [] => [] | x :: r => mut_stmt x :: ml r end in
  match t with
  | TLet x e => TLet x (mut_expr e)
  | TAssign x e => TAssign x (mut_expr e)
  | TPrint e => TPrint (mut_expr e)
  | TIf c a b => TIf (mut_expr c) (ml a) (ml b)
  | TWhile c a => TWhile (mut_expr c) (ml a)
  | TBlock a => TBlockNoCleanup (ml a)
  | TLetResult x e => TLetResult x (mut_expr e)
  | TPanic => TPanicSwallowed
  | other => other
  end.
Definition mut_prog (q : list tstmt) : list tstmt := map mut_stmt q.
Fixpoint mut2_stmt (t : tstmt) {struct t} : tstmt :=
  let ml := fix ml (q : list tstmt) : list tstmt :=
    match q with [] => [] | x :: r => mut2_stmt x :: ml r end in
  match t with
  | TLet x e => TLet x (mut2_expr e)
  | TAssign x e => TAssign x (mut2_expr e)
  | TPrint e => TPrint (mut2_expr e)
  | TIf c a b => TIf (mut2_expr c) (ml a) (ml b)
  | TWhile c a => TWhile (mut2_expr c) (ml a)
  | TBlock a => TBlockFifoCleanup (ml a)
  | TLetResult x e => TLetResult x (mut2_expr e)
  | TPanic => TPanicSwallowed
  | other => other
  end.
Definition mut2_prog (q : list tstmt) : list tstmt :=
  map mut2_stmt q.
Definition b2z (b : bool) : Z := if b then 1 else 0.
"""

def coq_run(stage, exprs, progs, elisions):
    lines = ["Require Import ZArith List.",
             "Import ListNotations.", "Open Scope Z_scope.",
             "Require Import Nox.Core.",
             "Require Import Nox.Correspondence.",
             "Require Import Nox.TranslationValidation.",
             MUTANT_DEFS]
    def emit(term):
        lines.append(f"Eval vm_compute in {term}.")
    el = "[" + "; ".join(coq_expr(e) for e in exprs) + "]"
    pl = "[" + "; ".join(coq_stmts(p) for p in progs) + "]"
    emit(f"map (fun e => [b2z (check_expr e (lower_expr e));"
         f" b2z (check_expr e (mut_expr (lower_expr e)));"
         f" b2z (check_expr e (mut2_expr (lower_expr e)))]) {el}")
    emit(f"map (fun p => [b2z (check_prog p (lower_prog p));"
         f" b2z (check_prog p (mut_prog (lower_prog p)));"
         f" b2z (check_prog p (mut2_prog (lower_prog p)))]) {pl}")
    emit(f"map (fun e => enc_outcome (eval [] e)) {el}")
    emit(f"map (fun e => enc_outcome (teval [] (lower_expr e))) {el}")
    emit(f"map (fun p => enc_s_outcome (exec 10000 init_state p)) {pl}")
    emit(f"map (fun p => enc_s_outcome "
         f"(texec 10000 init_state (lower_prog p))) {pl}")
    elis = "; ".join(
        f"[b2z (check_expr (EIndex [{'; '.join(z(x) for x in xs)}] "
        f"(ELit {z(n)})) (TIndexElided "
        f"[{'; '.join(z(x) for x in xs)}] (TLit {z(n)})))]"
        for xs, n in elisions)
    emit(f"[{elis}]")
    src = stage / "GeneratedR4.v"
    src.write_text("\n".join(lines) + "\n")
    coqc = next((c for c in COQC_CANDIDATES
                 if c and Path(c).exists()), "")
    if not coqc:
        raise SystemExit("coqc not found: checker NOT run")
    r = subprocess.run([coqc, "-Q", str(ROCQ / "theories"), "Nox",
                        str(src)], capture_output=True, text=True,
                       timeout=900)
    if r.returncode != 0:
        raise SystemExit("coqc GeneratedR4.v failed:\n" +
                         (r.stdout + r.stderr)[-4000:])
    blocks = re.findall(r"=\s*(\[.*?\])\s*:\s*list \(list Z\)",
                        r.stdout, re.S)
    if len(blocks) != 7:
        raise SystemExit(f"expected 7 Coq blocks, got {len(blocks)}")
    return [eval(b.replace(";", ",")) for b in blocks]

# ---------------- real-IR shape layer ----------------
def gen_ir_program(rng):
    """Nox source over int vars; returns (src, site counts)."""
    counts = {"add": 0, "sub": 0, "mul": 0, "div": 0, "rem": 0}
    vars_ = ["a", "b", "c"]
    def expr(depth):
        if depth <= 0 or rng.random() < .35:
            return rng.choice(vars_)
        op = rng.choice(["+", "-", "*", "/", "%"])
        counts[{"+" : "add", "-": "sub", "*": "mul",
                "/": "div", "%": "rem"}[op]] += 1
        return f"({expr(depth - 1)} {op} {expr(depth - 1)})"
    lines = [f"let {v}: int = {rng.choice(SMALL + [100000, -7])};"
             for v in vars_]
    for _ in range(rng.randint(2, 4)):
        if rng.random() < .5:
            lines.append(f"print({expr(3)});")
        else:
            v = rng.choice(vars_)
            lines.append(f"{v} = {expr(2)};")
            lines.append(f"print({v});")
    return "\n".join(lines) + "\n", counts

def ir_shape_ok(ir, counts):
    """Textual per-site lowering shape. Unproved; see header."""
    def n(pat):
        return len(re.findall(pat, ir))
    if n(r"call \{i32,i1\} @llvm\.sadd\.with\.overflow\.i32") \
            != counts["add"]:
        return False
    if n(r"call \{i32,i1\} @llvm\.ssub\.with\.overflow\.i32") \
            != counts["sub"]:
        return False
    if n(r"call \{i32,i1\} @llvm\.smul\.with\.overflow\.i32") \
            != counts["mul"]:
        return False
    if n(r"= sdiv i32") != counts["div"]:
        return False
    if n(r"= srem i32") != counts["rem"]:
        return False
    traps = (counts["add"] + counts["sub"] + counts["mul"]
             + 2 * (counts["div"] + counts["rem"]))
    if n(r"br i1 %\w+, label %panic\d+") != traps:
        return False
    # Panic blocks are shared across sites (by line/reason):
    # every distinct panic branch target must be a block
    # containing exactly the nix.panic call, and there are
    # no extra panic calls.
    targets = set(re.findall(r"br i1 %\w+, label %(panic\d+)", ir))
    blocks = dict(re.findall(
        r"^(panic\d+):\n(call void @Nox\.panic\(|"
        r"call void @Nox\.panic_swallowed\()", ir, re.M))
    if set(blocks) != targets:
        return False
    if any(not v.startswith("call void @nix.panic(")
           for v in blocks.values()):
        return False
    if n(r"call void @Nox\.panic\(") != len(targets):
        return False
    return True

def ir_mutants(ir):
    """Textual mutants injected into real frontend IR."""
    out = {}
    m = re.sub(r"(%pair\d+) = call \{i32,i1\} "
               r"@llvm\.s(?:add|sub|mul)\.with\.overflow\.i32"
               r"\(i32 (%\w+), i32 (%\w+)\)",
               r"\1 = add i32 \2, \3", ir, count=1)
    if m != ir:
        out["wrapping"] = m
    m = re.sub(r"br i1 %\w+, label %panic\d+, label %(\w+)",
               r"br label %\1", ir, count=1)
    if m != ir:
        out["dropped_panic_branch"] = m
    m = ir.replace("call void @nix.panic(",
                   "call void @nix.panic_swallowed(", 1)
    if m != ir:
        out["swallowed_panic"] = m
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=20261227)
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    t0 = time.time()
    rng = random.Random(args.seed)
    gen = Gen(rng)
    n_expr = max(1, int(1000 * args.scale))
    n_prog = max(1, int(500 * args.scale))
    n_elis = max(1, int(200 * args.scale))
    n_ir = max(1, int(200 * args.scale))
    exprs = [gen.expr(4) for _ in range(n_expr)]
    progs = [gen.stmt_prog() for _ in range(n_prog)]
    elisions = []
    for _ in range(n_elis):
        xs = [rng.choice(SMALL) for _ in range(rng.randint(1, 6))]
        n = rng.randint(-2, len(xs) + 2)
        elisions.append((xs, n))
    failures = []
    with tempfile.TemporaryDirectory(prefix="r4-") as td:
        stage = Path(td)
        (ev, pv, e_src, e_tgt, p_src, p_tgt,
         elis_v) = coq_run(stage, exprs, progs, elisions)
        # checker acceptance of model lowering: all
        expr_accept = sum(1 for v in ev if v[0] == 1)
        prog_accept = sum(1 for v in pv if v[0] == 1)
        if expr_accept != n_expr:
            failures.append(f"expr lower accepted "
                            f"{expr_accept}/{n_expr}")
        if prog_accept != n_prog:
            failures.append(f"prog lower accepted "
                            f"{prog_accept}/{n_prog}")
        # mutant rejection (only where mutant actually differs)
        mut_trials = mut_rejected = 0
        for e, v in zip(exprs, ev):
            if expr_mutatable(e):
                mut_trials += 1
                mut_rejected += (v[1] == 0)
            if expr_has(e, ("add",)):
                # mut2 changes TAdd sites only
                mut_trials += 1
                mut_rejected += (v[2] == 0)
        for p, v in zip(progs, pv):
            if stmt_mutatable(p):
                mut_trials += 1
                mut_rejected += (v[1] == 0)
            if stmt_mutatable(p, ("add",)):
                mut_trials += 1
                mut_rejected += (v[2] == 0)
        if mut_rejected != mut_trials:
            failures.append(f"model mutants rejected "
                            f"{mut_rejected}/{mut_trials}")
        # outcome equivalence source vs lowered target
        expr_outcome_eq = sum(1 for a, b in zip(e_src, e_tgt)
                              if a == b)
        prog_outcome_eq = sum(1 for a, b in zip(p_src, p_tgt)
                              if a == b)
        if expr_outcome_eq != n_expr:
            failures.append(f"expr outcome eq "
                            f"{expr_outcome_eq}/{n_expr}")
        if prog_outcome_eq != n_prog:
            failures.append(f"prog outcome eq "
                            f"{prog_outcome_eq}/{n_prog}")
        # elision acceptance exactly under precondition
        elis_ok = 0
        for (xs, n), v in zip(elisions, elis_v):
            expect = 1 if 0 <= n < len(xs) else 0
            elis_ok += (v[0] == expect)
        if elis_ok != n_elis:
            failures.append(f"elision verdicts {elis_ok}/{n_elis}")
        # real-IR shape layer
        ir_ok = ir_mut_trials = ir_mut_rejected = 0
        ir_sites = {"add": 0, "sub": 0, "mul": 0, "div": 0,
                    "rem": 0}
        neg_control = False
        for i in range(n_ir):
            src, counts = gen_ir_program(rng)
            for k in ir_sites:
                ir_sites[k] += counts[k]
            f = stage / f"ir{i}.nx"
            f.write_text(src)
            r = subprocess.run([str(NX), "ir", str(f)],
                               capture_output=True, text=True,
                               timeout=60)
            if r.returncode != 0:
                failures.append(f"ir{i}: nxc-self ir failed: "
                                f"{r.stderr[:200]}")
                continue
            ir = r.stdout
            if ir_shape_ok(ir, counts):
                ir_ok += 1
            else:
                failures.append(f"ir{i}: shape mismatch "
                                f"counts={counts}")
            if i == 0:
                bad = dict(counts); bad["add"] += 1
                neg_control = not ir_shape_ok(ir, bad)
            for name, mut in ir_mutants(ir).items():
                ir_mut_trials += 1
                if not ir_shape_ok(mut, counts):
                    ir_mut_rejected += 1
                else:
                    failures.append(f"ir{i}: mutant {name} "
                                    f"not rejected")
        if ir_ok != n_ir:
            failures.append(f"real IR shape ok {ir_ok}/{n_ir}")
        if ir_mut_rejected != ir_mut_trials:
            failures.append(f"real IR mutants rejected "
                            f"{ir_mut_rejected}/{ir_mut_trials}")
        if not neg_control:
            failures.append("negative control not caught")
    result = {
        "seed": args.seed, "scale": args.scale,
        "expr_programs": n_expr, "stmt_programs": n_prog,
        "elision_trials": n_elis, "real_ir_programs": n_ir,
        "expr_lower_accepted": expr_accept,
        "prog_lower_accepted": prog_accept,
        "model_mutant_trials": mut_trials,
        "model_mutants_rejected": mut_rejected,
        "expr_outcome_equal": expr_outcome_eq,
        "prog_outcome_equal": prog_outcome_eq,
        "elision_verdicts_correct": elis_ok,
        "real_ir_shape_ok": ir_ok,
        "real_ir_sites": ir_sites,
        "real_ir_mutant_trials": ir_mut_trials,
        "real_ir_mutants_rejected": ir_mut_rejected,
        "negative_control_caught": neg_control,
        "coverage": gen.cov,
        "failures": failures,
        "seconds": round(time.time() - t0, 1),
    }
    print(json.dumps(result, indent=1))
    if args.out:
        Path(args.out).write_text(json.dumps(result, indent=1)
                                  + "\n")
    return 1 if failures else 0

if __name__ == "__main__":
    sys.exit(main())
