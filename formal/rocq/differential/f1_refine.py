#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""F1 frontend-to-model-IR refinement harness (Python part).

Pipeline per generated program:
  1. Generate a straight-line Nox program in the F1 subset plus its
     model (xs, stmt list over Nox.Core constructors).
  2. Run the real frontend (`nxc-self ir`) and translate the emitted
     LLVM-ish IR text of @main into a rinstr list over the
     Nox.RealIR constructors (see interface notes below).
  3. Textual mutants of the real IR (wrapping arithmetic, dropped
     panic branch / bounds check / div guard / cleanup, swallowed
     panic, reordered cleanup) are translated the same way.
  4. Round-trip control: rinstr -> canonical IR text -> rinstr must
     be identical.
  5. A generated Coq batch imports Nox.RealIR and vm_computes, per
     program: check_real xs p instrs, r_obs (rexec rinit instrs),
     s_obs (exec (prog_fuel p) (mkState [] [] [] [] []) [SBlock p]),
     and check_real for each selected mutant.  Expectations: every
     genuine program accepted, r_obs = s_obs, every mutant
     rejected, round-trip exact, zero translator errors, and a
     negative control (one corrupted expected verdict) is caught.

This harness only generates terms and translates text; all verdicts
and observable outcomes are computed by Coq.  It is a differential
refinement check, not a proof about LLVM IR semantics: the
translator itself is unproved Python (see FORMAL.md / THEOREMS.md
for the proved layers it complements).

RealIR interface assumed (exact constructors; nat args emitted
%nat, Z args plain):
  arith_op: OAdd OSub OMul
  rval: RReg nat | RLit Z
  rinstr:
    IStore slot a            slot:nat a:rval
    ILoad r slot             nat nat
    IOverflow op pair a b    arith_op nat rval rval
    IExtractVal r pair       nat nat
    IExtractFlag f pair      nat nat
    IBranchPanic f reason    nat panic_reason
    IBranchPanicSwallowed f  nat
    IIcmpEqLit f a n         nat rval Z
    IAnd f a b               nat nat nat   (flag registers)
    ISdiv r a b              nat rval rval
    ISrem r a b              nat rval rval
    ISext r a                nat rval
    IIcmpUgeLit f a n        nat rval Z
    IArrayZero slot len      nat nat
    IArrayStoreLit gep slot idx n   nat nat nat Z
    IArrayLoad gep r slot a  nat nat nat rval
    ISextPrint v a           nat rval      (sext result, source)
    IPrintLit n              Z
    IPanicCall reason        panic_reason
    IRet
    IAddWrap r a b           nat rval rval
    ISubWrap r a b           nat rval rval
    IMulWrap r a b           nat rval rval
    IPanicSwallowed
  check_real (xs:list Z) (p:list stmt) (instrs:list rinstr) : bool
  rexec rinit instrs, r_obs, s_obs, exec, prog_fuel p.
The Python tuple representation stores plain register ids for
IAnd/ISext/ISextPrint sources; coq_rinstr() emits IAnd operands
as nat and ISext/ISextPrint sources as (RReg id), matching
theories/RealIR.v.

Canonicalization (translator):
  * Array slot is 1000 (further array slots 1001, ...); int slots
    are their rank among int allocas in the alloc block.
  * Registers are renamed to sequential ids in definition order in
    the entry/ok flow.  Slot allocas, %argc/%argv and the exitcode
    load get no register id (exitcode load + ret becomes IRet).
  * argc/argv stores are stripped; panic blocks are resolved to
    IBranchPanic reason / IBranchPanicSwallowed via the
    @nix.panic.siteK reason string; an explicit panic call in flow
    becomes IPanicCall reason (following unreachable skipped),
    nix.panic_swallowed in flow becomes IPanicSwallowed.
  * Anything outside the subset raises TranslatorError (counted).
    In particular literal-only binops, which the frontend promotes
    to i64, are translator errors by design; the generator never
    emits them.

Generator subset: optional array decl first (xs len 1..6), 2-3 int
vars, straight-line lets/assigns/prints, exprs depth <= 3 over
vars/literals/index, every binop subtree contains a var or index,
div/rem divisors are a var or a literal in {0,-1,2,-3,7}, index is
a var or an in/out-of-range literal, neg of a non-literal, 0-3
defer print(id) interspersed, optional explicit panic("boom") as
last stmt (~10%).  Var ids are int declaration order 0..; the array
is not a model var (EIndex embeds xs).  Identity literals are
avoided as direct add/sub/mul operands (0 for +/-, 0/1 for *):
the inspected frontend strength-reduces those to a plain wrapping
op, which is not the overflow sequence check_real accepts
(verified by probe, e.g. `0 * a` -> `mul i32 0, %c`).

Usage: f1_refine.py [--seed N] [--scale F] [--programs N]
                    [--mutants-per-program K] [--chunk N]
                    [--no-coq] [--keep-stage] [--out results.json]
Default scale 1.0 = 2000 programs.  Exit 0 iff all expectations
met; exit 3 if Coq checking was requested but Nox.RealIR is not
compiled / coqc absent (NOT a pass); exit 1 on expectation failure.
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

MUTANT_CLASSES = ["wrapping", "dropped_panic_branch", "swallowed_panic",
                  "dropped_bounds", "dropped_guard", "dropped_cleanup",
                  "reordered_cleanup"]

# IR translator split into f1_ir_translate.py (structure guard);
# names re-exported here for existing callers.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from f1_ir_translate import (  # noqa: E402,F401
    ARRAY_SLOT, REASON_BY_STRING, STRING_BY_REASON, TranslatorError,
    defined_regs, emit_canonical_ir, make_mutants, panic_site_reasons,
    translate_ir)


# ---------------- generator ----------------
# Expr tuples: ("lit",n) ("var",x) ("add"|"sub"|"mul"|"div"|"rem",a,b)
#              ("neg",a) ("index",i)   -- index into the program xs
# Stmt tuples: ("let",x,e) ("assign",x,e) ("print",e)
#              ("defer",id) ("panic",)
LIT_POOL = ([-2147483648, -100000, -46341, -1000, 1000, 46340, 46341,
             100000, 2147483647] + list(range(-20, 21)))
DIVISOR_LITS = [0, -1, 2, -3, 7]
VAR_NAMES = ["a", "b", "c"]


def has_var(e):
    k = e[0]
    if k in ("var", "index"):
        return True
    if k == "lit":
        return False
    if k == "neg":
        return has_var(e[1])
    return has_var(e[1]) or has_var(e[2])


class Gen:
    def __init__(self, rng):
        self.r = rng
        self.cov = {}

    def hit(self, k):
        self.cov[k] = self.cov.get(k, 0) + 1

    def lit(self):
        self.hit("ELit")
        return ("lit", self.r.choice(LIT_POOL if self.r.random() < .35
                                      else list(range(-20, 21))))

    def leaf(self, vars_, xs):
        """Var/index/literal leaf; vars_ may be empty (then lit/index)."""
        opts = ["lit"]
        if vars_:
            opts += ["var", "var"]
        if xs is not None:
            opts += ["index"]
        k = self.r.choice(opts)
        if k == "var":
            self.hit("EVar")
            return ("var", self.r.choice(vars_))
        if k == "index":
            return self.index(xs, vars_)
        return self.lit()

    def index(self, xs, vars_):
        self.hit("EIndex")
        if vars_ and self.r.random() < .5:
            self.hit("index_var")
            return ("index", ("var", self.r.choice(vars_)))
        self.hit("index_lit")
        # in-range and out-of-range (both sides) literals
        return ("index", ("lit", self.r.randint(-2, len(xs) + 1)))

    def expr(self, depth, vars_, xs, need_var=False):
        """Expr of depth <= depth; need_var forces a var/index inside
        (used so no binop subtree is literal-only)."""
        r = self.r
        if depth <= 0 or r.random() < .3:
            e = self.leaf(vars_, xs)
            if need_var and not has_var(e):
                e = self.leaf(vars_, xs) if (vars_ or xs is not None) \
                    else e
                while not has_var(e) and (vars_ or xs is not None):
                    e = self.leaf(vars_, xs)
            return e
        k = r.choice(["add", "sub", "mul", "div", "rem", "neg", "index"]
                     if xs is not None else
                     ["add", "sub", "mul", "div", "rem", "neg"])
        if k == "index":
            return self.index(xs, vars_)
        if k == "neg":
            self.hit("ENeg")
            a = self.expr(depth - 1, vars_, xs, need_var=True)
            if a[0] == "lit":            # neg of non-literal only
                a = self.leaf(vars_, xs)
                while a[0] == "lit":
                    a = self.leaf(vars_, xs)
            return ("neg", a)
        self.hit("E" + k.capitalize())
        if k in ("div", "rem"):
            # divisor: var or literal in DIVISOR_LITS, nothing else
            if vars_ and r.random() < .5:
                b = ("var", r.choice(vars_))
                self.hit("divisor_var")
            else:
                b = ("lit", r.choice(DIVISOR_LITS))
                self.hit("divisor_lit")
            a = self.expr(depth - 1, vars_, xs,
                          need_var=not has_var(b))
            return (k, a, b)
        a = self.expr(depth - 1, vars_, xs)
        b = self.expr(depth - 1, vars_, xs, need_var=not has_var(a))
        if need_var and not (has_var(a) or has_var(b)):
            b = self.leaf(vars_, xs)
            while not has_var(b):
                b = self.leaf(vars_, xs)
        # frontend strength-reduces identity literals to a plain
        # wrapping op (see module docstring); replace them
        ident = {"add": (0, 0), "sub": (None, 0),
                 "mul": ((0, 1), (0, 1))}[k]
        for side in (0, 1):
            child = (a, b)[side]
            bad = ident[side]
            if bad is not None and child[0] == "lit" and \
                    child[1] in (bad if isinstance(bad, tuple)
                                 else (bad,)):
                self.hit("identity_lit_avoided")
                child = ("lit", r.choice([2, -3, 7]))
                if side == 0:
                    a = child
                else:
                    b = child
        return (k, a, b)

    def program(self):
        r = self.r
        xs = None
        if r.random() < .7:
            xs = [r.randint(-99, 99) for _ in range(r.randint(1, 6))]
            self.hit("array")
        nvars = r.randint(2, 3)
        stmts = []
        for x in range(nvars):
            earlier = list(range(x))
            if x == 0 and xs is None:
                e = self.lit()
            elif r.random() < .35:
                e = self.lit()
            else:
                e = self.expr(2, earlier, xs, need_var=True)
            stmts.append(("let", x, e))
            self.hit("SLet")
        vars_ = list(range(nvars))
        for _ in range(r.randint(3, 6)):
            if r.random() < .55:
                if r.random() < .1:
                    e = self.lit()
                    self.hit("print_lit")
                else:
                    e = self.expr(3 if r.random() < .7 else 2,
                                  vars_, xs, need_var=True)
                stmts.append(("print", e))
                self.hit("SPrint")
            else:
                x = r.choice(vars_)
                e = self.expr(3 if r.random() < .7 else 2,
                              vars_, xs, need_var=True)
                stmts.append(("assign", x, e))
                self.hit("SAssign")
        # 0-3 defers interspersed after the first let
        ndefer = r.randint(0, 3)
        sampled = r.sample(range(1, 1000), ndefer) if ndefer else []
        for did in sampled:
            pos = r.randint(1, len(stmts))
            stmts.insert(pos, ("defer", did))
            self.hit("SDefer")
        # registration order (insertion positions are random)
        defer_ids = [s[1] for s in stmts if s[0] == "defer"]
        if r.random() < .1:
            stmts.append(("panic",))
            self.hit("SPanic")
        return {"xs": xs if xs is not None else [],
                "has_array": xs is not None,
                "stmts": stmts, "defer_ids": defer_ids,
                "source": program_source(xs, stmts)}


def expr_source(e):
    k = e[0]
    if k == "lit":
        return str(e[1])
    if k == "var":
        return VAR_NAMES[e[1]]
    if k == "index":
        return f"xs[{expr_source(e[1])}]"
    if k == "neg":
        return f"(-{expr_source(e[1])})"
    op = {"add": "+", "sub": "-", "mul": "*", "div": "/", "rem": "%"}[k]
    return f"({expr_source(e[1])} {op} {expr_source(e[2])})"


def program_source(xs, stmts):
    lines = []
    if xs is not None:
        vals = ", ".join(str(v) for v in xs)
        lines.append(f"let xs: int[{len(xs)}] = [{vals}];")
    for s in stmts:
        if s[0] == "let":
            lines.append(f"let {VAR_NAMES[s[1]]}: int = "
                         f"{expr_source(s[2])};")
        elif s[0] == "assign":
            lines.append(f"{VAR_NAMES[s[1]]} = {expr_source(s[2])};")
        elif s[0] == "print":
            lines.append(f"print({expr_source(s[1])});")
        elif s[0] == "defer":
            lines.append(f"defer print({s[1]});")
        elif s[0] == "panic":
            lines.append('panic("boom");')
    return "\n".join(lines) + "\n"


# ---------------- model JSON encoding ----------------
# {"xs": [Z...], "stmts": [stmt...]}
# stmt: ["let",x,expr] ["assign",x,expr] ["print",expr]
#       ["defer",id] ["panic"]
# expr: ["lit",n] ["var",x] ["add"|"sub"|"mul"|"div"|"rem",a,b]
#       ["neg",a] ["index",i]      (index into top-level xs)
#       ["index",[Z...],i]         (explicit array, also accepted)
def expr_to_json(e):
    if e[0] in ("lit", "var"):
        return [e[0], e[1]]
    if e[0] in ("neg", "index"):
        return [e[0], expr_to_json(e[1])]
    return [e[0], expr_to_json(e[1]), expr_to_json(e[2])]


def stmt_to_json(s):
    if s[0] in ("let", "assign"):
        return [s[0], s[1], expr_to_json(s[2])]
    if s[0] == "print":
        return ["print", expr_to_json(s[1])]
    if s[0] == "defer":
        return ["defer", s[1]]
    return ["panic"]


def model_to_json(xs, stmts):
    return {"xs": list(xs), "stmts": [stmt_to_json(s) for s in stmts]}


def _check_int(v, what):
    if not isinstance(v, int) or isinstance(v, bool):
        raise ValueError(f"{what} must be an integer, got {v!r}")
    return v


def expr_from_json(e, xs):
    if not isinstance(e, list) or not e:
        raise ValueError(f"bad expr {e!r}")
    k = e[0]
    if k == "lit" and len(e) == 2:
        return ("lit", _check_int(e[1], "lit"))
    if k == "var" and len(e) == 2:
        x = _check_int(e[1], "var")
        if x < 0:
            raise ValueError("var id must be >= 0")
        return ("var", x)
    if k == "neg" and len(e) == 2:
        return ("neg", expr_from_json(e[1], xs))
    if k == "index" and len(e) == 2:
        return ("index", expr_from_json(e[1], xs))
    if k == "index" and len(e) == 3:
        arr = e[1]
        if not isinstance(arr, list):
            raise ValueError("index array must be a list")
        for v in arr:
            _check_int(v, "index array element")
        # explicit array must match top-level xs: the model term
        # embeds it in EIndex while check_real takes xs separately,
        # and the F1 subset has exactly one array.
        if list(arr) != list(xs):
            raise ValueError("explicit index array != top-level xs")
        return ("index", expr_from_json(e[2], xs))
    if k in ("add", "sub", "mul", "div", "rem") and len(e) == 3:
        return (k, expr_from_json(e[1], xs), expr_from_json(e[2], xs))
    raise ValueError(f"bad expr {e!r}")


def model_from_json(obj):
    if not isinstance(obj, dict) or "xs" not in obj or "stmts" not in obj:
        raise ValueError('model must be {"xs":[...],"stmts":[...]}')
    xs = obj["xs"]
    if not isinstance(xs, list):
        raise ValueError("xs must be a list")
    for v in xs:
        _check_int(v, "xs element")
    if not isinstance(obj["stmts"], list):
        raise ValueError("stmts must be a list")
    stmts = []
    for s in obj["stmts"]:
        if not isinstance(s, list) or not s:
            raise ValueError(f"bad stmt {s!r}")
        k = s[0]
        if k in ("let", "assign") and len(s) == 3:
            x = _check_int(s[1], "var")
            if x < 0:
                raise ValueError("var id must be >= 0")
            stmts.append((k, x, expr_from_json(s[2], xs)))
        elif k == "print" and len(s) == 2:
            stmts.append(("print", expr_from_json(s[1], xs)))
        elif k == "defer" and len(s) == 2:
            d = _check_int(s[1], "defer id")
            if d < 0:
                raise ValueError("defer id must be >= 0")
            stmts.append(("defer", d))
        elif k == "panic" and len(s) == 1:
            stmts.append(("panic",))
        else:
            raise ValueError(f"bad stmt {s!r}")
    return list(xs), stmts


# ---------------- Coq term emission ----------------
def coq_z(n):
    # parenthesize negatives: (ELit -3) would parse as subtraction
    return f"({n})" if n < 0 else str(n)


def coq_nat(n):
    return f"{n}%nat"


def coq_list(items):
    return "[" + "; ".join(items) + "]"


def coq_xs(xs):
    return coq_list([coq_z(v) for v in xs])


def coq_expr(xs, e):
    k = e[0]
    if k == "lit":
        return f"(ELit {coq_z(e[1])})"
    if k == "var":
        return f"(EVar {coq_nat(e[1])})"
    if k == "index":
        return f"(EIndex {coq_xs(xs)} {coq_expr(xs, e[1])})"
    if k == "neg":
        return f"(ENeg {coq_expr(xs, e[1])})"
    ctor = {"add": "EAdd", "sub": "ESub", "mul": "EMul",
            "div": "EDiv", "rem": "ERem"}[k]
    return f"({ctor} {coq_expr(xs, e[1])} {coq_expr(xs, e[2])})"


def coq_stmt(xs, s):
    if s[0] == "let":
        return f"(SLet {coq_nat(s[1])} {coq_expr(xs, s[2])})"
    if s[0] == "assign":
        return f"(SAssign {coq_nat(s[1])} {coq_expr(xs, s[2])})"
    if s[0] == "print":
        return f"(SPrint {coq_expr(xs, s[1])})"
    if s[0] == "defer":
        return f"(SDefer {coq_nat(s[1])})"
    return "SPanic"


def coq_stmts(xs, stmts):
    return coq_list([coq_stmt(xs, s) for s in stmts])


def coq_rval(a):
    return f"(RReg {coq_nat(a[1])})" if a[0] == "RReg" \
        else f"(RLit {coq_z(a[1])})"


def coq_rinstr(ins):
    k, a = ins[0], ins[1:]
    if k == "IStore":
        return f"(IStore {coq_nat(a[0])} {coq_rval(a[1])})"
    if k == "ILoad":
        return f"(ILoad {coq_nat(a[0])} {coq_nat(a[1])})"
    if k == "IOverflow":
        return (f"(IOverflow {a[0]} {coq_nat(a[1])} "
                f"{coq_rval(a[2])} {coq_rval(a[3])})")
    if k in ("IExtractVal", "IExtractFlag"):
        return f"({k} {coq_nat(a[0])} {coq_nat(a[1])})"
    if k == "IBranchPanic":
        return f"(IBranchPanic {coq_nat(a[0])} {a[1]})"
    if k == "IBranchPanicSwallowed":
        return f"(IBranchPanicSwallowed {coq_nat(a[0])})"
    if k in ("IIcmpEqLit", "IIcmpUgeLit"):
        return f"({k} {coq_nat(a[0])} {coq_rval(a[1])} {coq_z(a[2])})"
    if k == "IAnd":
        return (f"(IAnd {coq_nat(a[0])} {coq_nat(a[1])} "
                f"{coq_nat(a[2])})")
    if k in ("ISdiv", "ISrem", "IAddWrap", "ISubWrap", "IMulWrap"):
        return (f"({k} {coq_nat(a[0])} {coq_rval(a[1])} "
                f"{coq_rval(a[2])})")
    if k in ("ISext", "ISextPrint"):
        return f"({k} {coq_nat(a[0])} (RReg {coq_nat(a[1])}))"
    if k == "IArrayZero":
        return f"(IArrayZero {coq_nat(a[0])} {coq_nat(a[1])})"
    if k == "IArrayStoreLit":
        return (f"(IArrayStoreLit {coq_nat(a[0])} {coq_nat(a[1])} "
                f"{coq_nat(a[2])} {coq_z(a[3])})")
    if k == "IArrayLoad":
        return (f"(IArrayLoad {coq_nat(a[0])} {coq_nat(a[1])} "
                f"{coq_nat(a[2])} {coq_rval(a[3])})")
    if k == "IPrintLit":
        return f"(IPrintLit {coq_z(a[0])})"
    if k == "IPanicCall":
        return f"(IPanicCall {a[0]})"
    if k in ("IRet", "IPanicSwallowed"):
        return k
    raise ValueError(f"unknown rinstr {ins!r}")


def coq_rinstrs(instrs):
    return coq_list([coq_rinstr(i) for i in instrs])



# ---------------- Coq batch ----------------
def find_coqc():
    for c in COQC_CANDIDATES:
        if c and Path(c).exists():
            return c
    return ""


_TOKEN = re.compile(r"\s*(?:(-?\d+)(?:%nat)?|([A-Za-z_][\w.]*)|(.))",
                    re.S)


def parse_coq_value(s):
    """Parse a printed Coq value (constructors, tuples, lists,
    numbers, booleans) into nested Python tuples/lists/ints/strs.
    %nat suffixes are stripped so nat/Z printings compare equal."""
    toks, pos = [], 0
    while pos < len(s):
        if s[pos].isspace():
            pos += 1
            continue
        m = _TOKEN.match(s, pos)
        if not m:
            raise ValueError(f"unparsable Coq output at {s[pos:]!r}")
        pos = m.end()
        if m.group(1) is not None:
            toks.append(("num", int(m.group(1))))
        elif m.group(2) is not None:
            toks.append(("id", m.group(2)))
        else:
            toks.append((m.group(3), m.group(3)))
    idx = [0]

    def peek():
        return toks[idx[0]] if idx[0] < len(toks) else (None, None)

    def primary():
        kind, val = peek()
        if kind == "num":
            idx[0] += 1
            return val
        if kind == "id":
            idx[0] += 1
            if val == "true":
                return True
            if val == "false":
                return False
            return ("id", val)
        if kind == "(":
            idx[0] += 1
            items = [expr()]
            while peek()[0] == ",":
                idx[0] += 1
                items.append(expr())
            if peek()[0] != ")":
                raise ValueError("expected ) in Coq output")
            idx[0] += 1
            return items[0] if len(items) == 1 else ("tuple", *items)
        if kind == "[":
            idx[0] += 1
            items = []
            if peek()[0] != "]":
                items.append(expr())
                while peek()[0] == ";":
                    idx[0] += 1
                    items.append(expr())
            if peek()[0] != "]":
                raise ValueError("expected ] in Coq output")
            idx[0] += 1
            return items
        raise ValueError(f"unexpected token {kind!r} in Coq output")

    def expr():
        head = primary()
        args = []
        while peek()[0] in ("num", "id", "(", "["):
            args.append(primary())
        if args:
            return ("app", head, *args)
        return head

    val = expr()
    if idx[0] != len(toks):
        raise ValueError("trailing tokens in Coq output")
    return val


def parse_coq_evals(stdout):
    """Values of successive `Eval vm_compute in ...` printings."""
    blocks = re.split(r"(?m)^\s*= ", stdout)[1:]
    vals = []
    for b in blocks:
        m = re.split(r"(?m)^\s*: ", b, maxsplit=1)
        vals.append(parse_coq_value(m[0].strip()))
    return vals


def coq_batch_source(items):
    """items: [{xs, stmts, instrs, mutants:[(class,instrs)]}]"""
    lines = ["Require Import ZArith List.",
             "Import ListNotations.",
             "Open Scope Z_scope.",
             "Require Import Nox.Core.",
             "Require Import Nox.RealIR."]
    for i, it in enumerate(items):
        lines.append(f"Definition f1_xs_{i} : list Z := "
                     f"{coq_xs(it['xs'])}.")
        lines.append(f"Definition f1_p_{i} : list stmt := "
                     f"{coq_stmts(it['xs'], it['stmts'])}.")
        lines.append(f"Definition f1_i_{i} : list rinstr := "
                     f"{coq_rinstrs(it['instrs'])}.")
        for j, (_, minstrs) in enumerate(it["mutants"]):
            lines.append(f"Definition f1_m_{i}_{j} : list rinstr := "
                         f"{coq_rinstrs(minstrs)}.")
        mut_checks = coq_list(
            [f"(check_real f1_xs_{i} f1_p_{i} f1_m_{i}_{j})"
             for j in range(len(it["mutants"]))])
        lines.append(
            f"Eval vm_compute in "
            f"(check_real f1_xs_{i} f1_p_{i} f1_i_{i}, "
            f"r_obs (rexec rinit f1_i_{i}), "
            f"s_obs (exec (prog_fuel f1_p_{i}) "
            f"(mkState [] [] [] [] []) [SBlock f1_p_{i}]), "
            f"{mut_checks}).")
    return "\n".join(lines) + "\n"


def run_coq_batch(items, chunk=200, stage=None, keep_stage=False):
    """Returns (results, seconds).  results[i] =
    {check:bool, r_obs, s_obs, mutant_checks:[bool]} with obs as
    parsed Coq values.  Raises RuntimeError if coqc/RealIR absent
    or compilation fails."""
    coqc = find_coqc()
    if not coqc:
        raise RuntimeError("coqc not found: RealIR check NOT run")
    if not (ROCQ / "theories" / "RealIR.vo").exists():
        raise RuntimeError("theories/RealIR.vo absent: RealIR check "
                           "NOT run (compile theories/RealIR.v first)")
    own_stage = stage is None
    if own_stage:
        stage = Path(tempfile.mkdtemp(prefix="f1_refine_"))
    results, t0 = [], time.perf_counter()
    try:
        for base in range(0, len(items), chunk):
            part = items[base:base + chunk]
            src = stage / f"GeneratedF1_{base}.v"
            src.write_text(coq_batch_source(part))
            r = subprocess.run(
                [coqc, "-Q", str(ROCQ / "theories"), "Nox", str(src)],
                capture_output=True, text=True, timeout=1800)
            if r.returncode != 0:
                raise RuntimeError(
                    f"coqc {src.name} failed:\n"
                    + (r.stdout + r.stderr)[-4000:])
            vals = parse_coq_evals(r.stdout)
            if len(vals) != len(part):
                raise RuntimeError(
                    f"expected {len(part)} Coq results, got "
                    f"{len(vals)} from {src.name}")
            for v in vals:
                if not (isinstance(v, tuple) and v[0] == "tuple"
                        and len(v) == 5):
                    raise RuntimeError(f"unexpected Coq result {v!r}")
                _, check, r_obs, s_obs, mut_checks = v
                results.append({"check": check, "r_obs": r_obs,
                                "s_obs": s_obs,
                                "mutant_checks": mut_checks})
    finally:
        if own_stage and not keep_stage:
            shutil.rmtree(stage, ignore_errors=True)
    return results, time.perf_counter() - t0


def evaluate(items, results, corrupt=False):
    """Expectation failures: genuine accepted, obs equal, mutants
    rejected.  corrupt=True flips the first expected verdict (the
    negative control: a correct harness must report a failure)."""
    failures = []
    for i, (it, res) in enumerate(zip(items, results)):
        want_check = not (corrupt and i == 0)
        if res["check"] is not want_check:
            failures.append({"program": i, "kind": "genuine_verdict",
                             "got": res["check"]})
        if res["r_obs"] != res["s_obs"]:
            failures.append({"program": i, "kind": "obs_mismatch",
                             "r_obs": repr(res["r_obs"]),
                             "s_obs": repr(res["s_obs"])})
        for (cls, _), mc in zip(it["mutants"], res["mutant_checks"]):
            if mc is not False:
                failures.append({"program": i, "kind": "mutant_accepted",
                                 "class": cls, "got": mc})
    return failures


# ---------------- harness ----------------
def run_frontend(source, stage, idx):
    src = stage / f"prog{idx}.nx"
    src.write_text(source)
    t0 = time.perf_counter()
    r = subprocess.run([str(NX), "ir", str(src)], capture_output=True,
                       text=True, timeout=60)
    dt = time.perf_counter() - t0
    if r.returncode != 0:
        raise RuntimeError(f"nxc-self ir failed: "
                           f"{(r.stdout + r.stderr)[-500:]}")
    return r.stdout, dt


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=20261228)
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--programs", type=int, default=0,
                    help="override program count (default 2000*scale)")
    ap.add_argument("--mutants-per-program", type=int, default=2,
                    help="cap on mutant trials per program, classes "
                         "balanced across the run (default 2)")
    ap.add_argument("--chunk", type=int, default=200,
                    help="programs per generated Coq file")
    ap.add_argument("--no-coq", action="store_true",
                    help="translator/mutant-translate/round-trip only")
    ap.add_argument("--keep-stage", action="store_true")
    ap.add_argument("--out", default="")
    args = ap.parse_args(argv)
    n_prog = args.programs or max(1, int(2000 * args.scale))
    rng = random.Random(args.seed)
    gen = Gen(rng)
    t_start = time.perf_counter()
    stage = Path(tempfile.mkdtemp(prefix="f1_refine_"))
    counts = {"programs": n_prog, "frontend_errors": 0,
              "translator_errors": 0, "rinstr_total": 0,
              "mutants_applicable": {}, "mutants_selected": {},
              "mutant_translator_errors": 0, "mutant_unchanged": 0,
              "roundtrip_ok": 0, "roundtrip_fail": 0,
              "roundtrip_skipped_nondense": 0,
              "genuine_mutant_forms": 0}
    failures = []
    items = []
    t_front = t_trans = t_mut = t_rt = 0.0
    selected_by_class = {c: 0 for c in MUTANT_CLASSES}
    try:
        for idx in range(n_prog):
            prog = gen.program()
            try:
                ir_text, dt = run_frontend(prog["source"], stage, idx)
            except RuntimeError as e:
                counts["frontend_errors"] += 1
                failures.append({"program": idx,
                                 "kind": "frontend_error",
                                 "detail": str(e),
                                 "source": prog["source"]})
                continue
            t_front += dt
            t0 = time.perf_counter()
            try:
                instrs = translate_ir(ir_text)
            except TranslatorError as e:
                counts["translator_errors"] += 1
                failures.append({"program": idx,
                                 "kind": "translator_error",
                                 "detail": str(e),
                                 "source": prog["source"]})
                continue
            t_trans += time.perf_counter() - t0
            counts["rinstr_total"] += len(instrs)
            mutant_forms = [i[0] for i in instrs if i[0] in (
                "IAddWrap", "ISubWrap", "IMulWrap", "IPanicSwallowed",
                "IBranchPanicSwallowed")]
            if mutant_forms:
                counts["genuine_mutant_forms"] += len(mutant_forms)
                failures.append({"program": idx,
                                 "kind": "genuine_mutant_form",
                                 "detail": str(mutant_forms),
                                 "source": prog["source"]})
            # round-trip control on every genuine program
            t0 = time.perf_counter()
            if defined_regs(instrs) == list(
                    range(len(defined_regs(instrs)))):
                try:
                    again = translate_ir(emit_canonical_ir(instrs))
                    if again == instrs:
                        counts["roundtrip_ok"] += 1
                    else:
                        counts["roundtrip_fail"] += 1
                        failures.append(
                            {"program": idx, "kind": "roundtrip",
                             "detail": "retranslated rinstr differs"})
                except TranslatorError as e:
                    counts["roundtrip_fail"] += 1
                    failures.append({"program": idx,
                                     "kind": "roundtrip",
                                     "detail": str(e)})
            else:
                counts["roundtrip_skipped_nondense"] += 1
            t_rt += time.perf_counter() - t0
            # mutants: all applicable counted; selection capped and
            # balanced toward least-selected classes
            t0 = time.perf_counter()
            applicable = make_mutants(ir_text, prog["defer_ids"])
            for cls in applicable:
                counts["mutants_applicable"][cls] = \
                    counts["mutants_applicable"].get(cls, 0) + 1
            order = sorted(
                applicable,
                key=lambda c: (selected_by_class[c],
                               (MUTANT_CLASSES.index(c) + idx)
                               % len(MUTANT_CLASSES)))
            mutants = []
            for cls in order[:args.mutants_per_program]:
                try:
                    minstrs = translate_ir(applicable[cls])
                except TranslatorError as e:
                    counts["mutant_translator_errors"] += 1
                    failures.append({"program": idx,
                                     "kind": "mutant_translator_error",
                                     "class": cls, "detail": str(e)})
                    continue
                if minstrs == instrs:
                    counts["mutant_unchanged"] += 1
                    failures.append({"program": idx,
                                     "kind": "mutant_unchanged",
                                     "class": cls})
                    continue
                mutants.append((cls, minstrs))
                selected_by_class[cls] += 1
                counts["mutants_selected"][cls] = \
                    counts["mutants_selected"].get(cls, 0) + 1
            t_mut += time.perf_counter() - t0
            items.append({"xs": prog["xs"], "stmts": prog["stmts"],
                          "instrs": instrs, "mutants": mutants,
                          "index": idx})
        coq_seconds = None
        coq_status = "skipped (--no-coq)"
        negative_control_caught = None
        if not args.no_coq:
            try:
                results, coq_seconds = run_coq_batch(
                    items, chunk=args.chunk, stage=stage)
            except RuntimeError as e:
                print(f"f1_refine: {e}", file=sys.stderr)
                coq_status = f"not run: {e}"
                report = _report(args, n_prog, counts, gen, failures,
                                 t_front, t_trans, t_mut, t_rt,
                                 coq_seconds, coq_status,
                                 negative_control_caught, t_start)
                _emit(report, args.out)
                return 3
            coq_status = "run"
            counts["genuine_accepted"] = sum(
                1 for r in results if r["check"] is True)
            counts["obs_equal"] = sum(
                1 for r in results if r["r_obs"] == r["s_obs"])
            counts["mutants_rejected"] = sum(
                1 for r in results for mc in r["mutant_checks"]
                if mc is False)
            counts["mutants_checked"] = sum(
                len(r["mutant_checks"]) for r in results)
            for f in evaluate(items, results):
                f = dict(f)
                f["program"] = items[f["program"]]["index"]
                failures.append(f)
            negative_control_caught = bool(
                evaluate(items, results, corrupt=True)) if items \
                else False
            if items and not negative_control_caught:
                failures.append({"kind": "negative_control_not_caught"})
    finally:
        if not args.keep_stage:
            shutil.rmtree(stage, ignore_errors=True)
    report = _report(args, n_prog, counts, gen, failures, t_front,
                     t_trans, t_mut, t_rt, coq_seconds, coq_status,
                     negative_control_caught, t_start)
    _emit(report, args.out)
    ok = not failures and counts["translator_errors"] == 0 and \
        counts["frontend_errors"] == 0
    print(f"f1_refine: {'PASS' if ok else 'FAIL'} "
          f"programs={n_prog} coq={coq_status} "
          f"failures={len(failures)}")
    return 0 if ok else 1


def _report(args, n_prog, counts, gen, failures, t_front, t_trans,
            t_mut, t_rt, coq_seconds, coq_status,
            negative_control_caught, t_start):
    return {
        "seed": args.seed, "scale": args.scale, "programs": n_prog,
        "mutants_per_program_cap": args.mutants_per_program,
        "counts": counts, "coverage": gen.cov,
        "coq_status": coq_status,
        "negative_control_caught": negative_control_caught,
        "timing_seconds": {
            "frontend_ir_total": round(t_front, 3),
            "translator_total": round(t_trans, 3),
            "mutants_total": round(t_mut, 3),
            "roundtrip_total": round(t_rt, 3),
            "coq_batch": (round(coq_seconds, 3)
                          if coq_seconds is not None else None),
            "wall_total": round(time.perf_counter() - t_start, 3),
        },
        "failures": failures[:50],
        "failure_count": len(failures),
    }


def _emit(report, out):
    print(json.dumps({k: report[k] for k in
                      ("seed", "programs", "counts", "coq_status",
                       "negative_control_caught", "timing_seconds",
                       "failure_count")}, indent=2, sort_keys=True))
    if out:
        Path(out).write_text(json.dumps(report, indent=2,
                                         sort_keys=True) + "\n")


if __name__ == "__main__":
    sys.exit(main())
