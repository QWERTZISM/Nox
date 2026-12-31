#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Per-program translation validation for the core subset (0.108).

For one program in the checked-integer core subset (formal/
core_semantics.smt2: i32 let/assign, checked + - * / %, unary
minus, comparisons, if/else, while, print of an i32), this
validator independently:

1. parses the source and evaluates it with a reference
   semantics (checked i32 arithmetic, trap = panic exit 101,
   outputs before a trap are kept) -- no compiler code is used;
2. asks the real driver for LLVM IR and checks the lowering
   shape per source site: every +,-,* site is a checked
   llvm.s{add,sub,mul}.with.overflow.i32 call, every /,% site
   is an sdiv/srem guarded by panic branches -- except a
   literal divisor other than 0/-1, where no trap is possible
   and the compiler correctly elides the guard (the literal
   divisor itself is then checked in the IR), comparisons are
   icmp, prints are printf calls, panic sites exist for every
   trapping site that can trap (counts are static sites, so
   loops/branches count once, exactly as emitted);
3. builds and runs the program and requires stdout and exit
   status (0, or 101 on trap) to match the reference exactly.

A mismatch at any layer is a validation failure for that
program.  This is translation validation, not a compiler
proof: it validates the programs it is run on, in the subset
above; anything outside the subset is rejected as
out-of-subset (exit 2), never silently passed.  See
formal/README.md for the honest scope.
"""
import re
import subprocess
import sys
from pathlib import Path

IMIN, IMAX = -2147483648, 2147483647
ROOT = Path(__file__).resolve().parent.parent


class OutOfSubset(Exception):
    pass


class Trap(Exception):
    pass


TOKEN_RE = re.compile(r"\s*(?:(\d+)|([A-Za-z_][A-Za-z0-9_]*)"
                      r"|(<=|>=|==|!=|[-+*/%<>=;:(){},]))")


def tokenize(src):
    src = re.sub(r"//[^\n]*", "", src)
    toks, pos = [], 0
    while pos < len(src):
        if src[pos:].strip() == "":
            break
        m = TOKEN_RE.match(src, pos)
        if not m:
            raise OutOfSubset(f"bad character {src[pos]!r}")
        pos = m.end()
        toks.append(m.group(1) or m.group(2) or m.group(3))
    return toks


class Parser:
    """Recursive descent for the core subset; AST is tuples."""

    def __init__(self, toks):
        self.toks, self.i = toks, 0
        self.counts = {"+": 0, "-": 0, "*": 0, "/": 0, "%": 0,
                       "cmp": 0, "print": 0,
                       # /,% sites whose divisor is a literal:
                       # the values (checked against the IR) and
                       # how many elide the guard (literal other
                       # than 0/-1 cannot trap).
                       "lit_divisors": [], "elided_div": 0}

    def peek(self):
        return self.toks[self.i] if self.i < len(self.toks) else None

    def next(self, want=None):
        t = self.peek()
        if want is not None and t != want:
            raise OutOfSubset(f"expected {want!r}, got {t!r}")
        self.i += 1
        return t

    def program(self):
        body = self.stmts(top=True)
        if self.peek() is not None:
            raise OutOfSubset(f"trailing token {self.peek()!r}")
        return body

    def stmts(self, top=False):
        out = []
        while self.peek() is not None and self.peek() != "}":
            out.append(self.stmt())
        if not top and self.peek() != "}":
            raise OutOfSubset("unterminated block")
        return out

    def block(self):
        self.next("{")
        body = self.stmts()
        self.next("}")
        return body

    def stmt(self):
        t = self.peek()
        if t == "let":
            self.next(); name = self.next()
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name or ""):
                raise OutOfSubset("let needs a name")
            self.next(":")
            if self.next() != "int":
                raise OutOfSubset("core subset is int only")
            self.next("="); e = self.expr(); self.next(";")
            return ("let", name, e)
        if t == "print":
            self.next(); self.next("("); e = self.expr()
            self.next(")"); self.next(";")
            if e[0] == "cmp":
                raise OutOfSubset("print of a comparison")
            self.counts["print"] += 1
            return ("print", e)
        if t == "if":
            self.next(); c = self.expr(); then = self.block()
            other = []
            if self.peek() == "else":
                self.next(); other = self.block()
            return ("if", c, then, other)
        if t == "while":
            self.next(); c = self.expr(); body = self.block()
            return ("while", c, body)
        if t == "{":
            return ("seq", self.block())
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", t or ""):
            name = self.next(); self.next("=")
            e = self.expr(); self.next(";")
            return ("assign", name, e)
        raise OutOfSubset(f"statement starting {t!r}")

    def expr(self):
        left = self.add()
        if self.peek() in ("<", ">", "<=", ">=", "==", "!="):
            op = self.next(); right = self.add()
            self.counts["cmp"] += 1
            return ("cmp", op, left, right)
        return left

    def add(self):
        left = self.mul()
        while self.peek() in ("+", "-"):
            op = self.next(); right = self.mul()
            self.counts[op] += 1
            left = ("bin", op, left, right)
        return left

    def mul(self):
        left = self.unary()
        while self.peek() in ("*", "/", "%"):
            op = self.next(); right = self.unary()
            self.counts[op] += 1
            if op in ("/", "%") and right[0] == "lit":
                self.counts["lit_divisors"].append(right[1])
                if right[1] not in (0, -1):
                    self.counts["elided_div"] += 1
            left = ("bin", op, left, right)
        return left

    def unary(self):
        if self.peek() == "-":
            self.next()
            e = self.unary()
            if e[0] == "lit":
                return ("lit", -e[1])
            self.counts["-"] += 1
            return ("neg", e)
        return self.atom()

    def atom(self):
        t = self.next()
        if t == "(":
            e = self.expr(); self.next(")")
            return e
        if t is not None and t.isdigit():
            v = int(t)
            if v > IMAX + 1:
                raise OutOfSubset("literal out of i32 range")
            return ("lit", v)
        if t is not None and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", t):
            return ("var", t)
        raise OutOfSubset(f"expression atom {t!r}")


def checked(v):
    if not IMIN <= v <= IMAX:
        raise Trap("arithmetic overflow")
    return v


def trunc_div(a, b):
    if b == 0 or (a == IMIN and b == -1):
        raise Trap("division")
    q = abs(a) // abs(b)
    return q if (a < 0) == (b < 0) else -q


def eval_expr(e, env):
    kind = e[0]
    if kind == "lit":
        return checked(e[1])
    if kind == "var":
        if e[1] not in env:
            raise OutOfSubset(f"unbound variable {e[1]}")
        return env[e[1]]
    if kind == "neg":
        return checked(-eval_expr(e[1], env))
    if kind == "cmp":
        a, b = eval_expr(e[2], env), eval_expr(e[3], env)
        return int({"<": a < b, ">": a > b, "<=": a <= b,
                    ">=": a >= b, "==": a == b, "!=": a != b}[e[1]])
    _, op, le, re_ = e
    a, b = eval_expr(le, env), eval_expr(re_, env)
    if op == "+":
        return checked(a + b)
    if op == "-":
        return checked(a - b)
    if op == "*":
        return checked(a * b)
    if op == "/":
        return trunc_div(a, b)
    q = trunc_div(a, b)
    return a - q * b


def run_reference(body, fuel=1000000):
    """Return (stdout, trapped) under the reference semantics."""
    env, out = {}, []
    steps = [0]

    def exec_stmts(stmts):
        for s in stmts:
            steps[0] += 1
            if steps[0] > fuel:
                raise OutOfSubset("reference fuel exhausted")
            kind = s[0]
            if kind == "let":
                env[s[1]] = eval_expr(s[2], env)
            elif kind == "assign":
                if s[1] not in env:
                    raise OutOfSubset(f"assign to unbound {s[1]}")
                env[s[1]] = eval_expr(s[2], env)
            elif kind == "print":
                out.append(f"{eval_expr(s[1], env)}\n")
            elif kind == "if":
                exec_stmts(s[2] if eval_expr(s[1], env) else s[3])
            elif kind == "while":
                while eval_expr(s[1], env):
                    steps[0] += 1
                    if steps[0] > fuel:
                        raise OutOfSubset("reference fuel exhausted")
                    exec_stmts(s[2])
            elif kind == "seq":
                exec_stmts(s[1])

    try:
        exec_stmts(body)
        return "".join(out), False
    except Trap:
        return "".join(out), True


def parse_source(src):
    parser = Parser(tokenize(src))
    body = parser.program()
    return body, parser.counts


def check_ir(counts, ir):
    """Structural IR-preservation checks; returns problem list."""
    problems = []
    calls = [ln for ln in ir.splitlines()
             if "call " in ln and not ln.startswith("declare")]
    def n_calls(needle):
        return sum(needle in ln for ln in calls)
    for op, intrinsic in (("+", "llvm.sadd.with.overflow.i32"),
                          ("-", "llvm.ssub.with.overflow.i32"),
                          ("*", "llvm.smul.with.overflow.i32")):
        got = n_calls(intrinsic)
        if got != counts[op]:
            problems.append(
                f"{op} sites {counts[op]} != checked {intrinsic} "
                f"calls {got}")
    for op, opcode in (("/", " sdiv i32 "), ("%", " srem i32 ")):
        got = sum(opcode in ln for ln in ir.splitlines())
        if got != counts[op]:
            problems.append(f"{op} sites {counts[op]} != {opcode.strip()} {got}")
    # A literal divisor other than 0/-1 cannot trap (no zero
    # divisor, no INT_MIN/-1), so the compiler elides its guard
    # entirely; those sites need no panic branch.  Verify the
    # literal divisors really reach the IR unchanged, so the
    # elision credit cannot mask a changed/variable divisor.
    if "lit_divisors" in counts:
        ir_lits = [int(m) for m in re.findall(
            r"s(?:div|rem) i32 [^,\n]+, (-?\d+)", ir)]
        if sorted(ir_lits) != sorted(counts["lit_divisors"]):
            problems.append(
                f"literal divisors {sorted(counts['lit_divisors'])} "
                f"!= IR literal divisors {sorted(ir_lits)}")
    panics = ir.count("label %panic")
    trapping = (sum(counts[op] for op in "+-*/%")
                - counts.get("elided_div", 0))
    if panics < trapping:
        problems.append(f"panic branches {panics} < trapping sites {trapping}")
    icmps = sum(" icmp " in ln for ln in ir.splitlines())
    if icmps < counts["cmp"]:
        problems.append(f"icmp {icmps} < comparisons {counts['cmp']}")
    prints = n_calls("@printf")
    if prints != counts["print"]:
        problems.append(f"print sites {counts['print']} != printf calls {prints}")
    if "define i32 @main" not in ir:
        problems.append("no @main definition in IR")
    return problems


def validate_source(src, driver, workdir):
    """Validate one core-subset program; (ok, detail) result.

    OutOfSubset propagates so callers can label it, never pass it.
    """
    body, counts = parse_source(src)
    want_out, want_trap = run_reference(body)
    workdir = Path(workdir)
    src_path = workdir / "tv.nx"
    src_path.write_text(src)
    ir_run = subprocess.run([str(driver), "ir", str(src_path)],
                            capture_output=True, text=True, timeout=120,
                            cwd=ROOT)
    if ir_run.returncode != 0:
        return False, f"driver ir failed: {(ir_run.stdout + ir_run.stderr)[-300:]}"
    problems = check_ir(counts, ir_run.stdout)
    if problems:
        return False, "IR preservation: " + "; ".join(problems)
    exe = workdir / "tvbin"
    if exe.exists():
        exe.unlink()
    build = subprocess.run([str(driver), "build", str(src_path),
                            "-O2", "-o", str(exe)],
                           capture_output=True, text=True, timeout=120,
                           cwd=ROOT)
    if build.returncode != 0:
        return False, f"build failed: {(build.stdout + build.stderr)[-300:]}"
    run = subprocess.run([str(exe)], capture_output=True, text=True,
                         timeout=30)
    want_rc = 101 if want_trap else 0
    if run.stdout != want_out or run.returncode != want_rc:
        return False, (f"run mismatch rc={run.returncode} want {want_rc}, "
                       f"stdout {run.stdout!r} want {want_out!r}")
    return True, (f"sites {counts}, trap={want_trap}, "
                  f"stdout {len(want_out)} bytes")


def main(argv):
    driver = ROOT / "nxc-self"
    args = [a for a in argv[1:] if not a.startswith("--driver=")]
    for a in argv[1:]:
        if a.startswith("--driver="):
            driver = Path(a.split("=", 1)[1])
    if len(args) != 1:
        print(__doc__.splitlines()[0])
        print("usage: translation_validate.py [--driver=PATH] prog.nx")
        return 2
    src = Path(args[0]).read_text()
    import tempfile
    try:
        with tempfile.TemporaryDirectory() as d:
            ok, detail = validate_source(src, driver, Path(d))
    except OutOfSubset as e:
        print(f"OUT-OF-SUBSET {args[0]}: {e}")
        return 2
    print(("VALID " if ok else "INVALID ") + f"{args[0]}: {detail}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
