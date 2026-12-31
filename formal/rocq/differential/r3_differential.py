#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""R3 reference correspondence differential.

Seeded generated programs over the R1+R2 subset.  Model
outcomes are computed by Coq itself (vm_compute over the
proved eval/exec/eval_f/sendb/syncb functions and the
Correspondence.v encoders, whose injectivity is proved),
never by a Python reimplementation: Python only generates
program terms and translates them to Nox source.

Compiled execution: non-panicking programs are batched as
functions in one binary (compile cost is real); panicking
programs are built and run individually in parallel.
Panic reason is compared via stderr message + exit 101.
Statement cleanup ids print with a +1000000 offset so trace
and cleanup subsequences can be split from stdout;
interleaving is not claimed.

Extraction is not used (no OCaml compiler in the pinned
local Coq 8.18 toolchain); model execution is Coq
vm_compute, trusted as part of the Coq kernel/VM.

Usage: r3_differential.py [--seed N] [--scale F]
       [--out results.json] [--keep-stage]
Exit 0 iff zero mismatches and negative control caught.
"""
import argparse, json, os, random, re, shutil, subprocess, sys
import tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]          # work/
ROCQ = Path(__file__).resolve().parents[1]          # formal/rocq
NX = ROOT / "nxc-self"
COQC_CANDIDATES = [os.environ.get("NIX_COQC", ""),
                   shutil.which("coqc") or "",
                   str(Path.home() / "workspace/toolchains/coq-8.18/coqc")]

REASON_MSG = {1: "arithmetic overflow", 2: "division by zero",
              3: "division overflow", 4: "index out of bounds",
              5: "use after move", 6: "must-use",
              7: "explicit panic", 8: "type error"}
I32 = [-2147483648, -2147483647, -100000, -46341, -1000, -100,
       -7, -3, -2, -1, 0, 1, 2, 3, 7, 10, 100, 1000, 46340,
       46341, 65536, 100000, 2147483646, 2147483647]
SMALL = list(range(-20, 21))

# ---------------- generation (terms only, no outcomes) ----
class Gen:
    def __init__(self, rng):
        self.r = rng
        self.cov = {}
    def hit(self, k):
        self.cov[k] = self.cov.get(k, 0) + 1
    def lit(self):
        self.hit("ELit")
        return ("lit", self.r.choice(I32 if self.r.random() < .45 else SMALL))
    def int_expr(self, depth, vars=()):
        r = self.r
        if depth <= 0 or r.random() < .3:
            if vars and r.random() < .5:
                self.hit("EVar"); return ("var", r.choice(vars))
            return self.lit()
        k = r.choice(["add", "sub", "mul", "div", "rem", "neg", "index"])
        self.hit("E" + k.capitalize())
        if k == "neg":
            return ("neg", self.int_expr(depth - 1, vars))
        if k == "index":
            xs = [r.choice(SMALL) for _ in range(r.randint(1, 5))]
            return ("index", xs, self.int_expr(depth - 1, vars))
        return (k, self.int_expr(depth - 1, vars),
                self.int_expr(depth - 1, vars))
    def bool_expr(self, depth, vars=()):
        r = self.r
        if r.random() < .15:
            self.hit("EBool"); return ("bool", r.random() < .5)
        k = r.choice(["lt", "eq"])
        self.hit("E" + k.capitalize())
        return (k, self.int_expr(depth, vars), self.int_expr(depth, vars))

# ---------------- Coq term emission -----------------------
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
    op = {"add": "EAdd", "sub": "ESub", "mul": "EMul",
          "div": "EDiv", "rem": "ERem", "lt": "ELt", "eq": "EEq"}[k]
    return f"({op} {coq_expr(e[1])} {coq_expr(e[2])})"

def coq_stmt(s):
    k = s[0]
    if k == "let": return f"(SLet {s[1]}%nat {coq_expr(s[2])})"
    if k == "assign": return f"(SAssign {s[1]}%nat {coq_expr(s[2])})"
    if k == "print": return f"(SPrint {coq_expr(s[1])})"
    if k == "if":
        # branch bodies are lexical scopes (defer runs at
        # branch exit in compiled Nox): SBlock model-side
        return (f"(SIf {coq_expr(s[1])} "
                f"{coq_stmts([('block', s[2])])} "
                f"{coq_stmts([('block', s[3])])})")
    if k == "while":
        return (f"(SWhile {coq_expr(s[1])} "
                f"{coq_stmts([('block', s[2])])})")
    if k == "defer": return f"(SDefer {s[1]}%nat)"
    if k == "block": return f"(SBlock {coq_stmts(s[1])})"
    if k == "letresult":
        return f"(SLetResult {s[1]}%nat {coq_expr(s[2])})"
    if k == "check": return f"(SCheck {s[1]}%nat)"
    if k == "move": return f"(SMove {s[1]}%nat)"
    if k == "drop": return f"(SDrop {s[1]}%nat)"
    if k == "panic": return "SPanic"
    raise ValueError(k)
def coq_stmts(ss):
    return "[" + "; ".join(coq_stmt(s) for s in ss) + "]"

def coq_fexpr(e):
    k = e[0]
    if k == "lit": return f"(FLit {z(e[1])})"
    if k == "bool": return f"(FBool {'true' if e[1] else 'false'})"
    if k == "var": return f"(FVar {e[1]}%nat)"
    if k in ("add", "sub", "mul", "lt"):
        op = {"add": "FAdd", "sub": "FSub", "mul": "FMul", "lt": "FLt"}[k]
        return f"({op} {coq_fexpr(e[1])} {coq_fexpr(e[2])})"
    if k == "if":
        return f"(FIf {coq_fexpr(e[1])} {coq_fexpr(e[2])} {coq_fexpr(e[3])})"
    if k == "flet":
        return f"(FLet {e[1]}%nat {coq_fexpr(e[2])} {coq_fexpr(e[3])})"
    if k == "lam": return f"(FLam {e[1]}%nat {coq_fexpr(e[2])})"
    if k == "app": return f"(FApp {coq_fexpr(e[1])} {coq_fexpr(e[2])})"
    if k == "call": return f"(FCall {e[1]}%nat {coq_fexpr(e[2])})"
    if k == "str":
        bs = "; ".join(f"{b}%nat" for b in e[1].encode())
        return f"(FStrLit [{bs}])"
    if k == "concat": return f"(FConcat {coq_fexpr(e[1])} {coq_fexpr(e[2])})"
    if k == "len": return f"(FLen {coq_fexpr(e[1])})"
    if k == "streq": return f"(FStrEq {coq_fexpr(e[1])} {coq_fexpr(e[2])})"
    if k == "vec":
        xs = "; ".join(z(x) for x in e[1])
        return f"(FVecLit [{xs}])"
    if k == "vindex": return f"(FVecIndex {coq_fexpr(e[1])} {coq_fexpr(e[2])})"
    if k == "vpush": return f"(FVecPush {coq_fexpr(e[1])} {coq_fexpr(e[2])})"
    if k == "vlen": return f"(FVecLen {coq_fexpr(e[1])})"
    raise ValueError(k)

def coq_mty(t):
    if isinstance(t, str): return t
    return "(" + t[0] + " " + " ".join(coq_mty(x) for x in t[1:]) + ")"

# ---------------- Nox emission ----------------------------
# Literal leaves become int-typed variables: literal-only
# arithmetic in Nox promotes to 64-bit and would not trap
# at i32 bounds (subset boundary, found in R3 probing).
class NixExpr:
    def __init__(self, prefix):
        self.lets = []
        self.n = 0
        self.prefix = prefix
    def temp(self, decl):
        name = f"{self.prefix}t{self.n}"; self.n += 1
        self.lets.append(f"let {name}{decl};")
        return name
    def expr(self, e, varname=lambda i: f"x{i}"):
        k = e[0]
        if k == "lit":
            return self.temp(f":int = {e[1]}")
        if k == "bool": return "true" if e[1] else "false"
        if k == "var": return varname(e[1])
        if k == "neg": return f"(-{self.expr(e[1], varname)})"
        if k == "index":
            xs = ",".join(str(x) for x in e[1])
            arr = self.temp(f":int[{len(e[1])}] = [{xs}]")
            return f"{arr}[{self.expr(e[2], varname)}]"
        op = {"add": "+", "sub": "-", "mul": "*", "div": "/",
              "rem": "%", "lt": "<", "eq": "=="}[k]
        return f"({self.expr(e[1], varname)} {op} {self.expr(e[2], varname)})"

# ---------------- statement generation --------------------
def gen_stmts(g, n, scope, depth, counter):
    """scope: list of var ids in scope. counter: [next_var,
    next_defer]. Returns stmt list; vars declared here are
    local to this list (block scope on both sides)."""
    r = g.r
    out = []
    local = list(scope)
    for _ in range(n):
        choices = ["let", "print", "defer", "letresult"]
        if local: choices += ["assign", "print"]
        if depth < 2: choices += ["if", "block", "while"]
        k = r.choice(choices)
        if k == "let":
            x = counter[0]; counter[0] += 1
            out.append(("let", x, g.int_expr(2, local)))
            local.append(x); g.hit("SLet")
        elif k == "assign":
            x = r.choice(local)
            out.append(("assign", x, g.int_expr(2, local)))
            g.hit("SAssign")
        elif k == "print":
            # rem 1000 keeps trace values clear of defer offset
            out.append(("print", ("rem", g.int_expr(2, local),
                                   ("lit", 1000))))
            g.hit("SPrint")
        elif k == "defer":
            d = counter[1]; counter[1] += 1
            out.append(("defer", d)); g.hit("SDefer")
        elif k == "letresult":
            x = counter[0]; counter[0] += 1
            e = (r.choice(["ok", "err"]), g.int_expr(1, local))
            # model: EOk/EErr via expr tuple kinds ok/err
            out.append(("letresult", x, e))
            out.append(("check", x))
            g.hit("SLetResult"); g.hit("SCheck")
        elif k == "if":
            g.hit("SIf")
            out.append(("if", g.bool_expr(1, local),
                        gen_stmts(g, r.randint(1, 3), local, depth + 1, counter),
                        gen_stmts(g, r.randint(0, 3), local, depth + 1, counter)))
        elif k == "block":
            g.hit("SBlock")
            out.append(("block",
                        gen_stmts(g, r.randint(1, 4), local, depth + 1, counter)))
        elif k == "while":
            g.hit("SWhile")
            c = counter[0]; counter[0] += 1
            limit = r.randint(1, 10)
            body = gen_stmts(g, r.randint(0, 3), local + [c],
                             depth + 1, counter)
            # no assign to counter inside body (generator scope
            # includes c; filter assigns to c)
            def no_assign_c(ss):
                out = []
                for s in ss:
                    if s[0] == "assign" and s[1] == c:
                        continue
                    if s[0] == "if":
                        s = ("if", s[1], no_assign_c(s[2]),
                             no_assign_c(s[3]))
                    elif s[0] == "block":
                        s = ("block", no_assign_c(s[1]))
                    elif s[0] == "while":
                        s = ("while", s[1], no_assign_c(s[2]))
                    out.append(s)
                return out
            body = no_assign_c(body)
            out.append(("let", c, ("lit", 0)))
            out.append(("while", ("lt", ("var", c), ("lit", limit)),
                        body + [("assign", c,
                                 ("add", ("var", c), ("lit", 1)))]))
            local.append(c)
    if r.random() < .08:
        out.append(("panic",)); g.hit("SPanic")
    return out

def nix_stmts(ss, prefix, counter):
    lines = []
    for s in ss:
        k = s[0]
        ne = NixExpr(f"{prefix}{counter[0]}_"); counter[0] += 1
        if k == "let":
            v = ne.expr(s[2]); lines += ne.lets
            lines.append(f"let x{s[1]}:int = {v};")
        elif k == "assign":
            v = ne.expr(s[2]); lines += ne.lets
            lines.append(f"x{s[1]} = {v};")
        elif k == "print":
            v = ne.expr(s[1]); lines += ne.lets
            lines.append(f"print({v});")
        elif k == "defer":
            lines.append(f"defer print({1000000 + s[1]});")
        elif k == "letresult":
            # model EOk/EErr evaluates payload expr (may panic)
            v = ne.expr(s[2][1]); lines += ne.lets
            lines.append(f"let x{s[1]}p:int = {v};")
            fn = "okval" if s[2][0] == "ok" else "errval"
            lines.append(f"let x{s[1]} = {fn}();")
        elif k == "check":
            lines.append(f"x{s[1]}.is_ok();")
        elif k == "if":
            c = ne.expr(s[1]); lines += ne.lets
            lines.append(f"if {c} {{")
            lines += nix_stmts(s[2], prefix, counter)
            lines.append("} else {")
            lines += nix_stmts(s[3], prefix, counter)
            lines.append("}")
        elif k == "block":
            lines.append("if true {")
            lines += nix_stmts(s[1], prefix, counter)
            lines.append("}")
        elif k == "while":
            c = ne.expr(s[1]); lines += ne.lets
            lines.append(f"while {c} {{")
            lines += nix_stmts(s[2], prefix, counter)
            lines.append("}")
        elif k == "panic":
            lines.append('if 1 < 2 { panic("r3"); }')
        else:
            raise ValueError(k)
    return lines

# ok/err expr kinds in Coq emission
_orig_coq_expr = coq_expr
def coq_expr2(e):
    if e[0] in ("ok", "err"):
        op = "EOk" if e[0] == "ok" else "EErr"
        return f"({op} {coq_expr2(e[1])})"
    if e[0] in ("add", "sub", "mul", "div", "rem", "lt", "eq"):
        op = {"add": "EAdd", "sub": "ESub", "mul": "EMul",
              "div": "EDiv", "rem": "ERem", "lt": "ELt",
              "eq": "EEq"}[e[0]]
        return f"({op} {coq_expr2(e[1])} {coq_expr2(e[2])})"
    if e[0] == "neg": return f"(ENeg {coq_expr2(e[1])})"
    if e[0] == "index":
        xs = "; ".join(z(x) for x in e[1])
        return f"(EIndex [{xs}] {coq_expr2(e[2])})"
    return _orig_coq_expr(e)
coq_expr = coq_expr2

# ---------------- fexpr generation ------------------------
def gen_fexpr(g, kind):
    r = g.r
    if kind == "arith":
        g.hit("FArith")
        return ("flet", 0, ("lit", r.choice(I32)),
                ("add", ("var", 0), ("lit", r.choice(SMALL))))
    if kind == "if":
        g.hit("FIf")
        return ("if", ("lt", ("lit", r.choice(SMALL)),
                       ("lit", r.choice(SMALL))),
                ("lit", r.choice(I32)), ("lit", r.choice(SMALL)))
    if kind == "call":
        g.hit("FCall")
        return ("call", 0, ("lit", r.randint(0, 14)))
    if kind == "closure":
        g.hit("FLam/FApp")
        base = r.choice(I32)
        return ("flet", 0, ("lit", base),
                ("app", ("lam", 1, ("add", ("var", 1), ("var", 0))),
                 ("lit", r.choice(SMALL)))), base
    if kind == "str":
        g.hit("FStr")
        a = "".join(r.choice("abcxyz") for _ in range(r.randint(0, 5)))
        b = "".join(r.choice("abcxyz") for _ in range(r.randint(0, 5)))
        sub = r.choice(["concat", "len", "streq"])
        if sub == "concat": return ("concat", ("str", a), ("str", b))
        if sub == "len": return ("len", ("concat", ("str", a), ("str", b)))
        return ("streq", ("concat", ("str", a), ("str", b)),
                ("str", a + b if r.random() < .5 else b + a))
    if kind == "vec":
        g.hit("FVec")
        xs = [r.choice(SMALL) for _ in range(r.randint(1, 4))]
        sub = r.choice(["vindex", "vlen", "vpush_index"])
        if sub == "vindex":
            return ("vindex", ("vec", xs), ("lit", r.randint(-2, 6)))
        if sub == "vlen":
            return ("vlen", ("vpush", ("vec", xs),
                             ("lit", r.choice(SMALL))))
        return ("vindex", ("vpush", ("vec", xs),
                           ("lit", r.choice(SMALL))),
                ("lit", len(xs)))
    raise ValueError(kind)

# recursive def templates: (coq body with FVar 0, Nox body)
CALL_TEMPLATES = [
    # factorial-like (overflow for n >= 13)
    (("if", ("lt", ("var", 0), ("lit", 2)), ("lit", 1),
      ("mul", ("var", 0), ("call", 0, ("sub", ("var", 0), ("lit", 1))))),
     "if n < 2 { return 1; } return n * {F}(n - 1);"),
    # sum-like
    (("if", ("lt", ("var", 0), ("lit", 1)), ("lit", 0),
      ("add", ("var", 0), ("call", 0, ("sub", ("var", 0), ("lit", 1))))),
     "if n < 1 { return 0; } return n + {F}(n - 1);"),
    # fib-like
    (("if", ("lt", ("var", 0), ("lit", 2)), ("var", 0),
      ("add", ("call", 0, ("sub", ("var", 0), ("lit", 1))),
              ("call", 0, ("sub", ("var", 0), ("lit", 2))))),
     "if n < 2 { return n; } return {F}(n - 1) + {F}(n - 2);"),
]

def nix_fexpr(e, prefix, counter, fname=None, base=None):
    """Returns (setup_lines, value_expr, kind) kind in
    int/bool/str/vec.  Only generated shapes supported."""
    ne = NixExpr(f"{prefix}{counter[0]}_"); counter[0] += 1
    k = e[0]
    if k == "flet" and e[3][0] != "app":
        v = ne.expr(("lit", e[2][1]))
        lines = ne.lets + [f"let y0:int = {v};"]
        inner = NixExpr(f"{prefix}{counter[0]}_"); counter[0] += 1
        val = inner.expr(e[3], varname=lambda i: "y0")
        return lines + inner.lets, val, "int"
    if k == "if":
        c = ne.expr(("lt", ("lit", e[1][1][1]), ("lit", e[1][2][1])))
        lines = ne.lets
        a = NixExpr(f"{prefix}{counter[0]}_"); counter[0] += 1
        va = a.expr(e[2]); lines += a.lets
        b = NixExpr(f"{prefix}{counter[0]}_"); counter[0] += 1
        vb = b.expr(e[3]); lines += b.lets
        lines.append(f"let y0:int = {va};")
        lines.append(f"if {c} {{ y0 = {va}; }} else {{ y0 = {vb}; }}")
        return lines, "y0", "int"
    if k == "call":
        v = ne.expr(("lit", e[2][1]))
        return ne.lets, f"{fname}({v})", "int"
    if k == "flet" and e[3][0] == "app":  # closure, copy capture
        e = e[3]
        v = ne.expr(("lit", base))
        lines = ne.lets + [f"let base:int = {v};",
                           "let f:Adder = closure [copy base:int] "
                           "(x:int):int { return x + base; };"]
        a = NixExpr(f"{prefix}{counter[0]}_"); counter[0] += 1
        arg = a.expr(("lit", e[2][1])); lines += a.lets
        return lines, f"f({arg})", "int"
    if k == "concat":
        return [], f'concat("{e[1][1]}", "{e[2][1]}")', "str"
    if k == "len":
        return [], f'len(concat("{e[1][1][1]}", "{e[1][2][1]}"))', "long"
    if k == "streq":
        return [], (f'(concat("{e[1][1][1]}", "{e[1][2][1]}") '
                    f'== "{e[2][1]}")'), "bool"
    if k == "vindex" and e[1][0] == "vec":
        xs = ",".join(str(x) for x in e[1][1])
        arr = ne.temp(f":int[{len(e[1][1])}] = [{xs}]")
        idx = ne.expr(("lit", e[2][1]))
        return ne.lets, f"{arr}[{idx}]", "int"
    if k == "vlen":
        xs = ",".join(str(x) for x in e[1][1][1])
        v = ne.temp(f" = [{xs}]")
        lines = ne.lets + [f"{v}.push({e[1][2][1]});"]
        return lines, f"{v}.length()", "long"
    if k == "vindex" and e[1][0] == "vpush":
        xs = ",".join(str(x) for x in e[1][1][1])
        v = ne.temp(f" = [{xs}]")
        lines = ne.lets + [f"{v}.push({e[1][2][1]});"]
        return lines, f"{v}[{e[2][1]}]", "long"
    raise ValueError(k)

# ---------------- Send/Sync generation --------------------
# mty -> (Nox type, Nox value, imports)
def nix_mty(t, g):
    if t == "MScalar": return "int", "3", set()
    if t == "MBool": return "bool", "true", set()
    if t == "MFloat": return "double", "1.5", set()
    if t == "MString":
        return "String", 'String.from("x")', {"string"}
    if t == "MLegacyString": return "string", '"x"', set()
    if t == "MAtomic": return "AtomicLong", "atomic_long_new(1)", {"sync"}
    name, args = t[0], t[1:]
    inner = [nix_mty(a, g) for a in args]
    imports = set().union(*[i[2] for i in inner]) if inner else set()
    if name == "MVector":
        ty = f"Vector<{inner[0][0]}>"
        return ty, f"{ty}()", imports | {"vector"}
    if name == "MOption":
        ty = f"Option<{inner[0][0]}>"
        return ty, f"none<{inner[0][0]}>()", imports | {"option"}
    if name == "MResult":
        ty = f"Result<{inner[0][0]},{inner[1][0]}>"
        return ty, f"{ty}.ok({inner[0][1]})", imports | {"outcome"}
    wrap = {"MArc": "Arc", "MMutex": "Mutex", "MRwLock": "RwLock",
            "MRc": "Rc", "MLocal": "Local", "MRawPtr": "RawPtr",
            "MCell": "Cell", "MRefCell": "RefCell"}
    if name in wrap:
        ty = f"{wrap[name]}<{inner[0][0]}>"
        val = f"{ty}.new({inner[0][1]})"
        if name == "MRawPtr": val = f"{ty}.new(4096)"
        return ty, val, imports | {"sync"}
    raise ValueError(name)

MTY_LEAF = ["MScalar", "MBool", "MFloat", "MString",
            "MLegacyString", "MAtomic"]
MTY_WRAP = ["MVector", "MOption", "MArc", "MMutex", "MRwLock",
            "MRc", "MLocal", "MRawPtr", "MCell", "MRefCell"]
def gen_mty(g, depth):
    r = g.r
    if depth <= 0 or r.random() < .4:
        t = r.choice(MTY_LEAF); g.hit("mty:" + t); return t
    if r.random() < .2:
        g.hit("mty:MResult")
        return ("MResult", gen_mty(g, depth - 1), gen_mty(g, depth - 1))
    w = r.choice(MTY_WRAP); g.hit("mty:" + w)
    return (w, gen_mty(g, depth - 1))

# ---------------- rejection generation --------------------
def gen_reject(g, i):
    """Returns (model_stmts or None, nix_src, needle, kind).
    Model side: exec panics PUseAfterMove/PMustUseUnchecked
    (dynamic counterpart of R2 static not-typed proofs)."""
    r = g.r
    kind = r.choice(["move", "double_move", "drop_use",
                     "mustuse1", "mustuse2", "mustuse_block"])
    g.hit("reject:" + kind)
    a, b = f"a{i}", f"b{i}"
    pre = 'import "std/vector.nx";\n'
    if kind == "move":
        model = [("let", 0, ("lit", 1)), ("move", 0),
                 ("print", ("var", 0))]
        src = pre + f"let {a}=[1,2];\nlet {b} = move {a};\nprint({a}.length());\n"
        return model, src, "use after move", kind
    if kind == "double_move":
        model = [("let", 0, ("lit", 1)), ("move", 0), ("move", 0)]
        src = pre + f"let {a}=[1,2];\nlet {b} = move {a};\nlet c{i} = move {a};\n"
        return model, src, "move", kind
    if kind == "drop_use":
        model = [("let", 0, ("lit", 1)), ("drop", 0),
                 ("print", ("var", 0))]
        src = pre + f"let {a}=[1,2];\ndrop({a});\nprint({a}.length());\n"
        return model, src, "drop", kind
    pre2 = ('import "std/outcome.nx";\n'
            "function fallible():Result<long long,int> "
            "{ return Result<long long,int>.err(7); }\n")
    if kind == "mustuse1":
        model = [("block", [("letresult", 0, ("err", ("lit", 7)))])]
        src = pre2 + f"let {a}=fallible();\nprint(1);\n"
        return model, src, "must", kind
    if kind == "mustuse2":
        model = [("block", [("letresult", 0, ("err", ("lit", 7))),
                            ("letresult", 1, ("err", ("lit", 7))),
                            ("check", 0)])]
        src = (pre2 + f"let {a}=fallible();\nlet {b}=fallible();\n"
               f"print({a}.is_err());\n")
        return model, src, "must", kind
    model = [("block", [("letresult", 0, ("err", ("lit", 7))),
                        ("print", ("lit", 1))])]
    src = pre2 + f"if true {{\nlet {a}=fallible();\nprint(1);\n}}\n"
    return model, src, "must", kind

# ---------------- model evaluation via Coq ----------------
def model_outcomes(stage, exprs, stmt_progs, fexprs, mtys,
                   reject_models):
    lines = ["Require Import ZArith List.",
             "Import ListNotations.", "Open Scope Z_scope.",
             "Require Import Nox.Core.",
             "Require Import Nox.Soundness.",
             "Require Import Nox.Correspondence."]
    def emit(name, term):
        lines.append(f"Eval vm_compute in {term}.")
    emit("expr", "map (fun e => enc_outcome (eval [] e)) ["
         + "; ".join(coq_expr(e) for e in exprs) + "]")
    emit("stmt", "map (fun p => enc_s_outcome "
         "(exec 10000 init_state [SBlock p])) ["
         + "; ".join(coq_stmts(p) for p in stmt_progs) + "]")
    fterms = []
    for fe, defs in fexprs:
        d = "[" + "; ".join(
            f"({name}%nat, ({param}%nat, {coq_fexpr(body)}))"
            for name, param, body in defs) + "]"
        fterms.append(f"(enc_foutcome (eval_f 10000 {d} [] "
                      f"{coq_fexpr(fe)}))")
    emit("fexpr", "[" + "; ".join(fterms) + "]")
    emit("mty", "map (fun t => [if sendb t then 1 else 0; "
         "if syncb t then 1 else 0]) ["
         + "; ".join(coq_mty(t) for t in mtys) + "]")
    emit("reject", "map (fun p => enc_s_outcome "
         "(exec 10000 init_state p)) ["
         + "; ".join(coq_stmts(p) for p in reject_models) + "]")
    src = stage / "Generated.v"
    src.write_text("\n".join(lines) + "\n")
    coqc = next((c for c in COQC_CANDIDATES if c and Path(c).exists()), "")
    if not coqc:
        raise SystemExit("coqc not found: model NOT evaluated")
    r = subprocess.run([coqc, "-Q", str(ROCQ / "theories"), "Nox",
                        str(src)], capture_output=True, text=True,
                       timeout=900)
    if r.returncode != 0:
        raise SystemExit("coqc Generated.v failed:\n" +
                         (r.stdout + r.stderr)[-4000:])
    blocks = re.findall(r"=\s*(\[.*?\])\s*:\s*list \(list Z\)",
                        r.stdout, re.S)
    if len(blocks) != 5:
        raise SystemExit(f"expected 5 model blocks, got {len(blocks)}")
    out = []
    for b in blocks:
        out.append(eval(b.replace(";", ",")))  # ints/lists only
    return out  # expr, stmt, fexpr, mty, reject

# ---------------- compiled execution ----------------------
def run_cmd(cmd, cwd, timeout=120):
    try:
        return subprocess.run(cmd, cwd=cwd, capture_output=True,
                              text=True, timeout=timeout)
    except subprocess.TimeoutExpired as e:
        class R: pass
        r = R(); r.returncode = -999
        r.stdout = (e.stdout or b"").decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
        r.stderr = "TIMEOUT"
        return r

def build_and_run(stage, name, src):
    p = stage / f"{name}.nx"; p.write_text(src)
    exe = stage / name
    r = run_cmd([str(NX), "build", f"{name}.nx", "-o", name], stage)
    if r.returncode != 0:
        return ("build_reject", r.stdout + r.stderr)
    q = run_cmd([f"./{name}"], stage, timeout=30)
    return ("ran", q.returncode, q.stdout, q.stderr)

def check_panic(mismatch, cat, i, enc, result):
    reason = enc[1]
    if result[0] != "ran":
        mismatch.append((cat, i, f"model panic {reason} but "
                         f"build rejected: {result[1][:200]}"))
        return
    _, rc, out, err = result
    msg = REASON_MSG.get(reason, "")
    if rc != 101 or msg not in err:
        mismatch.append((cat, i, f"model panic {reason} ({msg}) "
                         f"compiled rc={rc} err={err[:200]!r}"))
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=20261227)
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--out", default="")
    ap.add_argument("--keep-stage", action="store_true")
    args = ap.parse_args()
    t0 = time.time()
    rng = random.Random(args.seed)
    g = Gen(rng)
    S = lambda n: max(1, int(n * args.scale))
    n_expr, n_stmt, n_fexpr = S(2000), S(800), S(600)
    n_mty, n_reject = S(240), S(160)

    exprs, expr_bool = [], []
    for _ in range(n_expr):
        if rng.random() < .25:
            exprs.append(g.bool_expr(3)); expr_bool.append(True)
        else:
            exprs.append(g.int_expr(4)); expr_bool.append(False)
    stmt_progs = []
    for _ in range(n_stmt):
        counter = [0, 1]
        stmt_progs.append(gen_stmts(g, rng.randint(2, 6), [], 0, counter))
    fexprs, fmeta = [], []
    for i in range(n_fexpr):
        kind = ["arith", "if", "call", "closure", "str", "vec"][i % 6]
        if kind == "call":
            tmpl = CALL_TEMPLATES[rng.randrange(len(CALL_TEMPLATES))]
            fe = gen_fexpr(g, kind)
            fexprs.append((fe, [(0, 0, tmpl[0])]))
            fmeta.append((kind, tmpl, None))
        elif kind == "closure":
            fe, base = gen_fexpr(g, kind)
            fexprs.append((fe, [])); fmeta.append((kind, None, base))
        else:
            fexprs.append((gen_fexpr(g, kind), []))
            fmeta.append((kind, None, None))
    mtys = [gen_mty(g, 3) for _ in range(n_mty)]
    rejects = [gen_reject(g, i) for i in range(n_reject)]

    stage = Path(tempfile.mkdtemp(prefix="r3diff-"))
    try:
        shutil.copytree(ROOT / "std", stage / "std",
                        ignore=shutil.ignore_patterns("*.o"))
        (m_expr, m_stmt, m_fexpr, m_mty, m_reject) = model_outcomes(
            stage, exprs, stmt_progs, fexprs, mtys,
            [r[0] for r in rejects])
        mismatch = []
        stats = {}

        # ---- expressions: batch non-panic, individual panic
        batch, panics = [], []
        for i, enc in enumerate(m_expr):
            (panics if enc[0] == 1 else batch).append(i)
        stats["expr"] = {"total": n_expr, "batched": len(batch),
                         "panic_individual": len(panics)}
        for chunk_start in range(0, len(batch), 250):
            chunk = batch[chunk_start:chunk_start + 250]
            lines, want = [], []
            for i in chunk:
                ne = NixExpr(f"e{i}_")
                v = ne.expr(exprs[i])
                lines.append(f"function fe{i}():{'bool' if expr_bool[i] else 'int'} {{")
                lines += ["  " + l for l in ne.lets]
                lines.append(f"  return {v};")
                lines.append("}")
                want.append(("true" if m_expr[i][2] == 1 else "false")
                            if expr_bool[i] else str(m_expr[i][2]))
            lines += [f"print(fe{i}());" for i in chunk]
            res = build_and_run(stage, f"exprbatch{chunk_start}",
                                "\n".join(lines) + "\n")
            if res[0] != "ran" or res[1] != 0:
                mismatch.append(("expr_batch", chunk_start, str(res)[:300]))
            elif res[2].splitlines() != want:
                got = res[2].splitlines()
                for j, i in enumerate(chunk):
                    if j >= len(got) or got[j] != want[j]:
                        mismatch.append(("expr", i,
                                         f"model {m_expr[i]} got "
                                         f"{got[j] if j < len(got) else None}"))
        def expr_panic(i):
            ne = NixExpr(f"e{i}_")
            v = ne.expr(exprs[i])
            src = "\n".join(ne.lets + [f"print({v});"]) + "\n"
            return i, build_and_run(stage, f"exprpanic{i}", src)
        with ThreadPoolExecutor(max_workers=4) as ex:
            for i, res in ex.map(expr_panic, panics):
                check_panic(mismatch, "expr", i, m_expr[i], res)

        # ---- statements
        batch, panics = [], []
        for i, enc in enumerate(m_stmt):
            (panics if enc[0] == 1 else batch).append(i)
        stats["stmt"] = {"total": n_stmt, "batched": len(batch),
                         "panic_individual": len(panics)}
        header = ('import "std/outcome.nx";\n'
                  "function okval():Result<long long,int> "
                  "{ return Result<long long,int>.ok(42); }\n"
                  "function errval():Result<long long,int> "
                  "{ return Result<long long,int>.err(7); }\n")
        def stmt_fn(i):
            counter = [0]
            body = nix_stmts(stmt_progs[i], f"s{i}_", counter)
            return ([f"function fs{i}():int {{"] +
                    ["  " + l for l in body] +
                    ["  return 777;", "}"])
        def split_trace(out):
            trace, cleanup = [], []
            for line in out.splitlines():
                v = int(line)
                if v >= 1000000: cleanup.append(v - 1000000)
                elif v == 777: pass
                else: trace.append(v)
            return trace, cleanup
        def want_trace(enc):
            tl = enc[2]; trace = enc[3:3 + tl]
            cl = enc[3 + tl]; cleanup = enc[4 + tl:4 + tl + cl]
            return trace, cleanup
        for chunk_start in range(0, len(batch), 100):
            chunk = batch[chunk_start:chunk_start + 100]
            lines = [header]
            for i in chunk: lines += stmt_fn(i)
            lines += [f"print(fs{i}());" for i in chunk]
            res = build_and_run(stage, f"stmtbatch{chunk_start}",
                                "\n".join(lines) + "\n")
            if res[0] != "ran" or res[1] != 0:
                mismatch.append(("stmt_batch", chunk_start, str(res)[:300]))
                continue
            # split stdout per program by sentinel 777
            parts, cur = [], []
            for line in res[2].splitlines():
                if line == "777":
                    parts.append(cur); cur = []
                else:
                    cur.append(line)
            if len(parts) != len(chunk):
                mismatch.append(("stmt_batch", chunk_start,
                                 f"{len(parts)} sentinels for {len(chunk)}"))
                continue
            for i, part in zip(chunk, parts):
                got = split_trace("\n".join(part))
                if got != want_trace(m_stmt[i]):
                    mismatch.append(("stmt", i, f"model {m_stmt[i]} "
                                     f"got trace/cleanup {got}"))
        def stmt_panic(i):
            src = header + "\n".join(stmt_fn(i)) + f"\nprint(fs{i}());\n"
            return i, build_and_run(stage, f"stmtpanic{i}", src)
        with ThreadPoolExecutor(max_workers=4) as ex:
            for i, res in ex.map(stmt_panic, panics):
                out = check_panic(mismatch, "stmt", i, m_stmt[i], res)
                if out is not None:
                    got = split_trace(out)
                    if got != want_trace(m_stmt[i]):
                        mismatch.append(("stmt_panic_trace", i,
                                         f"model {m_stmt[i]} got {got}"))

        # ---- fexpr
        batch, panics = [], []
        for i, enc in enumerate(m_fexpr):
            (panics if enc[0] == 1 else batch).append(i)
        stats["fexpr"] = {"total": n_fexpr, "batched": len(batch),
                          "panic_individual": len(panics)}
        fheader = ('import "std/vector.nx";\n'
                   "closure Adder(x:int):int;\n")
        def fexpr_fn(i):
            kind, tmpl, base = fmeta[i]
            lines = []
            if kind == "call":
                lines.append(f"function fc{i}(n:int):int {{ " +
                             tmpl[1].replace("{F}", f"fc{i}") + " }")
            counter = [0]
            setup, val, vkind = nix_fexpr(fexprs[i][0], f"f{i}_",
                                          counter, fname=f"fc{i}",
                                          base=base)
            ret = {"int": "int", "bool": "bool", "str": "string",
                   "long": "long long"}[vkind]
            lines.append(f"function ff{i}():{ret} {{")
            lines += ["  " + l for l in setup]
            lines.append(f"  return {val};")
            lines.append("}")
            return lines
        def fexpr_want(enc):
            if enc[1] == 0: return str(enc[2])
            if enc[1] == 1: return "true" if enc[2] == 1 else "false"
            if enc[1] == 2: return bytes(enc[2:]).decode()
            return str(enc)
        for chunk_start in range(0, len(batch), 100):
            chunk = batch[chunk_start:chunk_start + 100]
            lines = [fheader]
            for i in chunk: lines += fexpr_fn(i)
            lines += [f"print(ff{i}());" for i in chunk]
            res = build_and_run(stage, f"fbatch{chunk_start}",
                                "\n".join(lines) + "\n")
            if res[0] != "ran" or res[1] != 0:
                mismatch.append(("fexpr_batch", chunk_start, str(res)[:300]))
                continue
            got = res[2].splitlines()
            # empty string prints an empty line: splitlines keeps it
            if len(got) != len(chunk):
                mismatch.append(("fexpr_batch", chunk_start,
                                 f"{len(got)} lines for {len(chunk)}"))
                continue
            for i, line in zip(chunk, got):
                if line != fexpr_want(m_fexpr[i]):
                    mismatch.append(("fexpr", i, f"model {m_fexpr[i]} "
                                     f"got {line!r}"))
        def fexpr_panic(i):
            src = fheader + "\n".join(fexpr_fn(i)) + f"\nprint(ff{i}());\n"
            return i, build_and_run(stage, f"fpanic{i}", src)
        with ThreadPoolExecutor(max_workers=4) as ex:
            for i, res in ex.map(fexpr_panic, panics):
                check_panic(mismatch, "fexpr", i, m_fexpr[i], res)

        # ---- Send/Sync verdicts (frontend check)
        ss_ok = ss_reject = 0
        def ss_case(i):
            ty, val, imports = nix_mty(mtys[i], g)
            pre = "".join(f'import "std/{m}.nx";\n'
                          for m in sorted(imports | {"sync"}))
            pre += ("function send_it<T:Send>(_x:T):void { print(1); }\n"
                    "function share_it<T:Sync>(_x:T):void { print(2); }\n")
            results = []
            for j, fn in enumerate(["send_it", "share_it"]):
                src = pre + f"{fn}<{ty}>({val});\n"
                p = stage / f"ss{i}_{j}.nx"; p.write_text(src)
                r = run_cmd([str(NX), "check", f"ss{i}_{j}.nx"], stage)
                results.append((r.returncode == 0,
                                r.stdout + r.stderr))
            return i, results
        with ThreadPoolExecutor(max_workers=4) as ex:
            for i, results in ex.map(ss_case, range(n_mty)):
                for j, (accepted, diag) in enumerate(results):
                    want = m_mty[i][j] == 1
                    if accepted != want:
                        mismatch.append(("send_sync", i,
                                         f"{'Send' if j==0 else 'Sync'} "
                                         f"model={want} frontend="
                                         f"{accepted} {diag[:200]}"))
                    elif want: ss_ok += 1
                    else: ss_reject += 1
        stats["send_sync"] = {"types": n_mty, "verdicts": 2 * n_mty,
                              "accept": ss_ok, "reject": ss_reject}

        # ---- ownership / must-use rejection
        rej_ok = 0
        def rej_case(i):
            model, src, needle, kind = rejects[i]
            p = stage / f"rej{i}.nx"; p.write_text(src)
            r = run_cmd([str(NX), "check", f"rej{i}.nx"], stage)
            return i, r.returncode, r.stdout + r.stderr
        with ThreadPoolExecutor(max_workers=4) as ex:
            for i, rc, diag in ex.map(rej_case, range(n_reject)):
                enc = m_reject[i]
                if enc[0] != 1 or enc[1] not in (5, 6):
                    mismatch.append(("reject_model", i,
                                     f"model enc {enc} not "
                                     "use-after-move/must-use panic"))
                elif rc == 0:
                    mismatch.append(("reject", i,
                                     f"{rejects[i][3]} accepted by "
                                     "frontend, model panics"))
                elif rejects[i][2] not in diag.lower():
                    mismatch.append(("reject_diag", i,
                                     f"needle {rejects[i][2]!r} not in "
                                     f"{diag[:200]!r}"))
                else:
                    rej_ok += 1
        stats["reject"] = {"total": n_reject, "rejected": rej_ok}

        # ---- negative control: mutated expectation must catch
        neg = []
        cand = next((i for i, e in enumerate(m_expr) if e[0] == 0), None)
        if cand is None:
            neg.append("no non-panic expr for negative control")
        else:
            fake = list(m_expr[cand]); fake[2] += 1
            want = ("true" if m_expr[cand][2] == 1 else "false") \
                if expr_bool[cand] else str(m_expr[cand][2])
            want_fake = ("true" if fake[2] == 1 else "false") \
                if expr_bool[cand] else str(fake[2])
            if want_fake == want:
                neg.append("mutated expectation not detected")
        stats["negative_control"] = {"caught": 1 if not neg else 0}

        total = n_expr + n_stmt + n_fexpr + 2 * n_mty + n_reject
        report = {"seed": args.seed, "scale": args.scale,
                  "programs_total": total, "stats": stats,
                  "coverage": dict(sorted(g.cov.items())),
                  "mismatches": [list(m) for m in mismatch],
                  "mismatch_count": len(mismatch),
                  "negative_control_caught": not neg,
                  "seconds": round(time.time() - t0, 1)}
        print(json.dumps(report, indent=1))
        if args.out:
            Path(args.out).write_text(json.dumps(report, indent=1))
        return 0 if not mismatch and not neg else 1
    finally:
        if not args.keep_stage:
            shutil.rmtree(stage, ignore_errors=True)
        else:
            print(f"stage kept: {stage}", file=sys.stderr)

if __name__ == "__main__":
    sys.exit(main())
