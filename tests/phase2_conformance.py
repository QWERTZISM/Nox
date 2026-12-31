#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Phase 2 normative conformance (mission N02/N03/N06/N14/N16/
N18/N19 + Rocq R1 preparation checks).

- N02: formal/CLAUSE_MAP.md must map every SEMANTICS.md clause
  to an executable test or an explicit OPEN obligation; this
  suite executes boundary cases per clause family.
- N03: grammar precedence/associativity/literal-vs-cast are
  executed; fmt round-trip is idempotent and semantics
  preserving; malformed input is rejected with a located
  diagnostic (error recovery = reject, never miscompile).
- N06: FP matrix on Linux x86-64 via exact bit patterns
  (union view): NaN, signed zero, infinities, subnormals,
  conversions, and libm function ULP vs the Python oracle.
  Other targets are NOT claimed here (see CLAUSE_MAP S8.1).
- N14/N18: seeded translation validation (tools/
  translation_validate.py subset) plus richer O0/O2 programs
  (casts, loops, branches, side effects, traps) checked
  against a Python reference oracle. Seeds/counts printed;
  scale is far below the 1M/100k/50k campaign gates and is
  labelled as such.
- N16: formal inventory regenerated from tools/formal_check.py
  EXPECTED (10 models, 113 theorems); README must name every
  model; a bounds-elision mutant must be caught.
- N19: resource limits at and above each documented boundary
  (check-only where possible) with time/RSS bounds.
- Rocq R1-R6+F1: formal/rocq/ layout exists; check.sh exits 0
  with closed assumptions when coqc is provisioned (PATH,
  $NIX_COQC, or ~/workspace/toolchains/coq-8.18) and fails
  clearly (exit 3, never a pass) when it is absent; no .v file
  contains Admitted/Axiom/Parameter/Hypothesis and the
  machine-generated inventory reports every declaration closed.
"""
import math
import os
import random
import re
import resource
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
sys.path.insert(0, str(ROOT / "tools"))
checks = 0
failures = []
skips = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    print(("PASS " if ok else "FAIL ") + name +
          ("" if ok else f": {detail}"))
    if not ok:
        failures.append(name)


def skip(name, why):
    skips.append(name)
    print(f"SKIP {name} ({why})")


_counter = [0]


def build(tmp, src, opt="-O2", extra=()):
    _counter[0] += 1
    name = f"p2-{_counter[0]}"
    p = ROOT / f".{name}.nx"
    p.write_text(src)
    exe = tmp / name
    try:
        r = subprocess.run([FRONTEND, "build", str(p), opt, *extra,
                            "-o", str(exe)], capture_output=True,
                           text=True, timeout=300, cwd=ROOT)
    finally:
        p.unlink(missing_ok=True)
    return r, exe


def run_ok(tmp, name, src, expected, opt="-O2"):
    r, exe = build(tmp, src, opt)
    if r.returncode != 0:
        check(name, False, (r.stdout + r.stderr)[:500])
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True,
                       timeout=60, env={**os.environ,
                                        "NIX_BACKTRACE": "0"})
    check(name, q.returncode == 0 and q.stdout == expected,
          f"rc={q.returncode} out={q.stdout!r} want={expected!r} "
          f"err={q.stderr[:200]!r}")


def run_trap(tmp, name, src, reason, opt="-O2"):
    r, exe = build(tmp, src, opt)
    if r.returncode != 0:
        check(name, False, "build failed: " +
              (r.stdout + r.stderr)[:400])
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True,
                       timeout=60, env={**os.environ,
                                        "NIX_BACKTRACE": "0"})
    check(name, q.returncode == 101 and
          q.stderr.startswith(f"panic: {reason}"),
          f"rc={q.returncode} err={q.stderr[:200]!r}")


def reject(tmp, name, src, needle="error"):
    _counter[0] += 1
    p = ROOT / f".p2-rej-{_counter[0]}.nx"
    p.write_text(src)
    try:
        r = subprocess.run([FRONTEND, "check", str(p)],
                           capture_output=True, text=True,
                           timeout=120, cwd=ROOT)
    finally:
        p.unlink(missing_ok=True)
    out = r.stdout + r.stderr
    check(name, r.returncode != 0 and needle in out and
          re.search(r":\d+:\d+: error:", out) is not None,
          f"rc={r.returncode} out={out[:300]!r}")


# ---------- N02 clause map completeness ----------
def clause_map():
    sem = (ROOT / "SEMANTICS.md").read_text()
    ids = sorted(set(re.findall(r"\*\*(S\d+\.\d+[a-z]?)\b", sem)))
    cmap = (ROOT / "formal/CLAUSE_MAP.md").read_text()
    missing = [i for i in ids if f"| {i} |" not in cmap]
    check(f"N02 clause map covers {len(ids)} clauses",
          not missing, f"missing {missing}")
    opens = cmap.count("| OPEN")
    print(f"clause map: {len(ids)} clauses, {opens} OPEN rows")
    check("N02 open obligations explicit (not hidden)",
          opens == 0)


# ---------- N03 grammar ----------
def grammar(tmp):
    run_ok(tmp, "N03 precedence/associativity",
           "print(2+3*4,(2+3)*4,1<<2+1,10-4-3,100/10/2,"
           "2*3%4,1+2<4,3>2==true);\n"
           "print(-2*3,10%3+1,1<<1<<2);\n",
           "14 20 8 3 5 2 true true\n-6 2 8\n")
    run_ok(tmp, "N03 literal-vs-cast",
           "let a:int=(int)3.99;\n"
           "let b:double=(double)7;\n"
           "let c:unsigned char=200;\n"
           "print(a,b,(int)c,0x10,0b101);\n",
           "3 7 200 16 5\n")
    reject(tmp, "N03 suffix literal rejected", "print(5L);\n")
    reject(tmp, "N03 digit separator rejected",
           "let x:int=1_000;\n")
    reject(tmp, "N03 compound assignment rejected",
           "let x:int=1;\nx+=2;\n")
    reject(tmp, "N03 ternary rejected",
           "let x:int=true?1:2;\n")
    reject(tmp, "N03 missing operand located",
           "print(1+);\n", "missing operand")
    reject(tmp, "N03 unterminated block located",
           "if true {\nprint(1);\n")
    # fmt round-trip: idempotent + semantics preserving
    src = ("function add(a:int,b:int):int{return a+b;}\n"
           "let total:int=0;\n"
           "for i in range(0,5){total=total+add((int)i,1);}\n"
           "print(total,2+3*4);\n")
    f1 = subprocess.run([sys.executable, "tools/nix_tool.py",
                         "fmt", "-"], input=src,
                        capture_output=True, text=True, cwd=ROOT)
    f2 = subprocess.run([sys.executable, "tools/nix_tool.py",
                         "fmt", "-"], input=f1.stdout,
                        capture_output=True, text=True, cwd=ROOT)
    check("N03 fmt idempotent",
          f1.returncode == 0 and f1.stdout == f2.stdout,
          f1.stderr[:300])
    run_ok(tmp, "N03 fmt preserves semantics", f1.stdout,
           "15 14\n")
    run_ok(tmp, "N03 unformatted semantics equal", src, "15 14\n")
    # ast smoke: statement inventory is stable
    p = ROOT / ".p2-ast.nx"
    p.write_text(src)
    try:
        r = subprocess.run([FRONTEND, "ast", str(p)],
                           capture_output=True, text=True, cwd=ROOT)
    finally:
        p.unlink(missing_ok=True)
    check("N03 ast inventory", r.returncode == 0 and
          "print@" in r.stdout, r.stdout[:200] + r.stderr[:200])


# ---------- N06 floating point ----------
def bits_of(x):
    return struct.unpack("<Q", struct.pack("<d", x))[0]


def ulp_diff(a_bits, b_bits):
    def ordered(b):
        return b if b < 0x8000000000000000 else \
            0x10000000000000000 - b
    return abs(ordered(a_bits) - ordered(b_bits))


def floating_point(tmp):
    cases = [
        ("0.1", 0.1), ("1.0/3.0", 1.0 / 3.0),
        ("0.0/0.0", float("nan")), ("1.0/0.0", float("inf")),
        ("-1.0/0.0", float("-inf")), ("1.0/-0.0", float("-inf")),
        ("-0.0", -0.0), ("0.0", 0.0),
        ("4.9406564584124654e-324", 5e-324),  # min subnormal
        ("2.2250738585072014e-308", 2.2250738585072014e-308),
        ("1.7976931348623157e308", 1.7976931348623157e308),
        ("(double)16777217", float(16777217)),
        ("(double)(float)0.1", struct.unpack(
            "<f", struct.pack("<f", 0.1))[0]),
        ("1e308*10.0", float("inf")),
        ("-1e308*10.0", float("-inf")),
        ("5e-324/2.0", 0.0),  # subnormal underflow to zero
    ]
    lines = ['union D { raw:uint64_t; num:double; }',
             "let d=D(0);", "unsafe {"]
    for expr, _ in cases:
        lines.append(f"d.num={expr}; print(d.raw);")
    lines.append("}")
    r, exe = build(tmp, "\n".join(lines) + "\n")
    if r.returncode != 0:
        check("N06 FP bit matrix build", False,
              (r.stdout + r.stderr)[:400])
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True)
    got = [int(x) for x in q.stdout.split()]
    ok = len(got) == len(cases)
    detail = ""
    for (expr, want), g in zip(cases, got):
        w = bits_of(want)
        if math.isnan(want):
            good = (g >> 52) & 0x7FF == 0x7FF and \
                g & 0xFFFFFFFFFFFFF != 0
        else:
            good = g == w
        if not good:
            ok = False
            detail += f"{expr}: got {g:#x} want {w:#x}; "
    check(f"N06 FP bit matrix ({len(cases)} cases, x86-64)",
          ok, detail)
    run_ok(tmp, "N06 NaN comparisons / signed zero",
           "let n:double=0.0/0.0;\n"
           "print(n==n,n!=n,n<1.0,n>=1.0,-0.0==0.0);\n"
           "print((bool)n,(bool)0.0,(bool)-0.0);\n",
           "false true false false true\ntrue false false\n")
    run_trap(tmp, "N06 float->int NaN traps",
             "let n:double=0.0/0.0;\nprint((int)n);\n",
             "cast out of range")
    run_trap(tmp, "N06 float->int inf traps",
             "print((int)(1.0/0.0));\n", "cast out of range")
    run_ok(tmp, "N06 double->float overflow is inf, no trap",
           "let f:float=(float)1e300;\nprint(f);\n", "inf\n")
    # libm ULP vs Python oracle (same host libm expected;
    # tolerance recorded, not assumed exact for transcendentals)
    funcs = [("math_sqrt", math.sqrt, [2.0, 0.5, 12345.678]),
             ("math_sin", math.sin, [0.5, 1.0, -2.25]),
             ("math_cos", math.cos, [0.5, 1.0, -2.25]),
             ("math_exp", math.exp, [1.0, -3.5, 20.0]),
             ("math_log", math.log, [2.0, 0.25, 1000.0]),
             ("math_pow2", None, [1.5, 9.0, 0.125])]
    lines = ['import "std/nx/math.nx";',
             'union D { raw:uint64_t; num:double; }',
             "let d=D(0);", "unsafe {"]
    wants = []
    for name, fn, args in funcs:
        for a in args:
            if name == "math_pow2":
                lines.append(
                    f"d.num=math_pow({a!r},2.5); print(d.raw);")
                wants.append((f"pow({a},2.5)", a ** 2.5))
            else:
                lines.append(
                    f"d.num={name}({a!r}); print(d.raw);")
                wants.append((f"{name}({a})", fn(a)))
    lines.append("}")
    r, exe = build(tmp, "\n".join(lines) + "\n")
    if r.returncode != 0:
        check("N06 libm ULP build", False,
              (r.stdout + r.stderr)[:400])
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True)
    got = [int(x) for x in q.stdout.split()]
    worst = 0
    worst_name = ""
    for (name, want), g in zip(wants, got):
        u = ulp_diff(g, bits_of(want))
        if u > worst:
            worst, worst_name = u, name
    print(f"libm ULP: {len(wants)} samples, worst {worst} ULP "
          f"({worst_name}) vs Python/libm oracle, x86-64")
    check("N06 libm ULP <= 4 on x86-64", worst <= 4,
          f"worst {worst} at {worst_name}")


# ---------- N02 clause boundary execution ----------
def clause_boundaries(tmp):
    run_ok(tmp, "S1/S2 literal fitting + widening",
           "let a:short=100;\nlet b:int=(int)a;\n"
           "let m:int=-2147483648;\nprint(b,m,sizeof(bool));\n",
           "100 -2147483648 1\n")
    reject(tmp, "S1.3 literal out of range",
           "let x:int=2147483648;\n", "literal out of range")
    reject(tmp, "S2.1 no implicit widening",
           "let a:short=1;\nlet b:int=a;\n")
    reject(tmp, "S2.2 mixed operands rejected",
           "let a:int=1;\nlet b:double=2.0;\nprint(a+b);\n")
    run_trap(tmp, "S2.4 narrowing cast traps",
             "print((unsigned char)300);\n", "cast out of range")
    run_trap(tmp, "S3.1 unsigned overflow traps (no promotion)",
             "let a:unsigned char=250;\n"
             "let b:unsigned char=10;\nprint(a+b);\n",
             "arithmetic overflow")
    run_ok(tmp, "S3.3 div/mod signs",
           "print(-7/2,-7%2,7%-2,7/2);\n", "-3 -1 1 3\n")
    run_trap(tmp, "S3.3 INT_MIN/-1 traps",
             "let a:int=-2147483648;\nprint(a/-1);\n",
             "division overflow")
    run_ok(tmp, "S3.5 shift wraps through sign bit",
           "let a:int=1;\nlet m:int=-1;\nlet e:int=-8;\n"
           "print(a<<31,m<<1,e>>2);\n",
           "-2147483648 -2 -2\n")
    run_trap(tmp, "S3.5 shift count traps",
             "let a:int=1;\nprint(a<<32);\n",
             "shift count out of range")
    run_ok(tmp, "S3.7 wrapping intrinsics",
           "let m:int=2147483647;\nlet a:int=1;\n"
           "let lo:int=-2147483648;\n"
           "print(wrapping_add(m,1),wrapping_shl(a,32),"
           "wrapping_div(lo,-1));\n",
           "-2147483648 1 -2147483648\n")
    run_trap(tmp, "S3.7 wrapping_div by zero still traps",
             "print(wrapping_div(1,0));\n", "division by zero")
    run_ok(tmp, "S1.4/S2.7 enum numbering + cast",
           "enum Color { Red, Green, Blue }\n"
           "print((int)Color.Green);\n", "1\n")
    reject(tmp, "S2.7 int->enum rejected",
           "enum Color { Red, Green }\n"
           "let c:Color=(Color)1;\n")
    run_ok(tmp, "S6.1 layout natural vs packed",
           "struct P { tag:unsigned char; value:unsigned int; }\n"
           "packed struct Q { tag:unsigned char; "
           "value:unsigned int; }\n"
           "print(sizeof(P),offsetof(P,value),sizeof(Q),"
           "offsetof(Q,value));\n",
           "8 4 5 1\n")
    run_trap(tmp, "S6.3 index out of bounds traps",
             "import \"std/vector.nx\";\nlet a=[1,2,3];\nprint(a[3]);\n",
             "index out of bounds")
    run_ok(tmp, "S6.5 defer LIFO",
           "defer print(1);\ndefer print(2);\nprint(3);\n",
           "3\n2\n1\n")
    run_ok(tmp, "S0.4 assert message lazy",
           "function msg():string { print(99); "
           "return \"x\"; }\nassert(true,msg());\nprint(1);\n",
           "1\n")
    run_trap(tmp, "S0.1 panic exit 101 + format",
             "print(1);\npanic(\"boom\");\n", "explicit panic")
    reject(tmp, "S0.4 unreachable code after panic rejected",
           "panic(\"x\");\nprint(1);\n")
    reject(tmp, "S0.3 reserved name rejected",
           "function text_byte(x:int):int { return x; }\n")
    reject(tmp, "S5.1 pointer outside unsafe rejected",
           "let x:int=1;\nlet p=&x;\nprint(x);\n")
    reject(tmp, "S6.24 must-use Result discard rejected",
           "import \"std/nx/math.nx\";\n"
           "let r=Result<int,int>.ok(1);\n"
           "function f():Result<int,int> { "
           "return Result<int,int>.ok(2); }\n"
           "f();\nprint(r.unwrap());\n")


# ---------- N14/N18 generated + translation validation ----------
def gen_program(rng):
    lines = ["let a:int=%d;" % rng.randint(-50, 50),
             "let b:int=%d;" % rng.randint(1, 20),
             "let s:int=0;"]
    lines.append("for i in range(0,%d) {" % rng.randint(1, 12))
    lines.append("if i%2==0 { s=s+a+(int)i; } else { s=s-b; }")
    lines.append("}")
    lines.append("let c:int=(int)((double)s/3.0);")
    lines.append("while b>0 { b=b-1; s=s+1; }")
    lines.append("print(s,c,a*b);")
    return "\n".join(lines) + "\n"


def oracle(src):
    # Python reference for gen_program shape only
    m = re.search(r"let a:int=(-?\d+);\nlet b:int=(\d+);", src)
    a, b = int(m.group(1)), int(m.group(2))
    n = int(re.search(r"range\(0,(\d+)\)", src).group(1))
    s = 0
    for i in range(n):
        s = s + a + i if i % 2 == 0 else s - b
    c = int(s / 3.0)
    bb = b
    while bb > 0:
        bb -= 1
        s += 1
    return f"{s} {c} {a * bb}\n"


def generated(tmp):
    import translation_validate as tv
    rng = random.Random(20261227)
    tv_ok = tv_bad = 0
    for i in range(60):
        a, b = rng.randint(-99, 99), rng.randint(1, 30)
        n = rng.randint(1, 15)
        src = (f"let a:int={a};\nlet s:int=0;\n"
               f"let i:int=0;\nwhile i<{n} {{\n"
               f"if i%3==0 {{ s=s+a; }} else {{ s=s-{b}; }}\n"
               "i=i+1;\n}\nprint(s);\nprint(s/7);\n")
        try:
            ok, detail = tv.validate_source(src, FRONTEND, tmp)
        except tv.OutOfSubset as e:
            ok, detail = False, f"out of subset: {e}"
        if ok:
            tv_ok += 1
        else:
            tv_bad += 1
            print(f"TV FAIL {i}: {detail}")
    print(f"translation validation: seed 20261227, "
          f"{tv_ok} valid, {tv_bad} invalid of 60 "
          f"(subset: int/while/if/print, O2 in validator)")
    check("N14 translation validation 60 seeded programs",
          tv_bad == 0)
    # richer O0/O2 differential vs Python oracle
    bad = 0
    for i in range(40):
        src = gen_program(rng)
        want = oracle(src)
        outs = []
        for opt in ("-O0", "-O2"):
            r, exe = build(tmp, src, opt)
            if r.returncode != 0:
                outs.append("BUILDFAIL")
                continue
            q = subprocess.run([str(exe)], capture_output=True,
                               text=True, timeout=60)
            outs.append(q.stdout if q.returncode == 0
                        else f"rc{q.returncode}")
        if outs != [want, want]:
            bad += 1
            print(f"DIFF FAIL {i}: {outs} want {want!r}")
    print("generated differential: seed 20261227, 40 programs "
          "x O0/O2 vs Python oracle; scale note: campaign "
          "gates are 1M fuzz / 100k differential / 50k "
          "interpreter -- NOT met by this suite")
    check("N18 generated O0/O2 differential 40 programs",
          bad == 0)


# ---------- N16 formal inventory ----------
def formal_inventory(tmp):
    import formal_check
    models = sorted(formal_check.EXPECTED)
    theorems = sum(v.count("unsat")
                   for v in formal_check.EXPECTED.values())
    on_disk = sorted(str(p.relative_to(ROOT))
                     for p in (ROOT / "formal").glob("*.smt2"))
    check("N16 inventory matches disk (10 models)",
          models == on_disk and len(models) == 10,
          f"{models} vs {on_disk}")
    readme = (ROOT / "formal/README.md").read_text()
    missing = [m for m in models
               if Path(m).name not in readme]
    check(f"N16 README names all models ({theorems} theorems)",
          not missing, f"missing {missing}")
    env = {**os.environ,
           "NIX_Z3": str(ROOT / "tools/z3_local.py")}
    r = subprocess.run([sys.executable, "tools/formal_check.py"],
                       capture_output=True, text=True, cwd=ROOT,
                       env=env, timeout=300)
    if r.returncode == 3:
        skip("N16 formal_check", "no z3 obtainable")
    else:
        check("N15/N16 formal_check verdicts exact",
              r.returncode == 0, (r.stdout + r.stderr)[-400:])
        # negative control: weaken bounds definition
        src = (ROOT / "formal/bounds_elision.smt2").read_text()
        mutant = src.replace("(and (<= 0 idx) (< idx l))",
                             "(and (<= 0 idx) (<= idx l))", 1)
        check("N16 mutant applied", mutant != src)
        mp = tmp / "mutant.smt2"
        mp.write_text(mutant)
        q = subprocess.run([str(ROOT / "tools/z3_local.py"),
                            str(mp)], capture_output=True,
                           text=True, timeout=300)
        verdicts = [ln.strip() for ln in q.stdout.splitlines()
                    if ln.strip()]
        want = formal_check.EXPECTED[
            "formal/bounds_elision.smt2"]
        check("N16 negative control caught (mutant differs)",
              verdicts != want, f"{verdicts} vs {want}")


# ---------- N19 resource limits ----------
def limits(tmp):
    def timed_check(name, entry, want_ok, needle=""):
        t0 = time.time()
        r = subprocess.run([FRONTEND, "check", str(entry)],
                           capture_output=True, text=True,
                           timeout=600, cwd=ROOT)
        secs = time.time() - t0
        rss = resource.getrusage(
            resource.RUSAGE_CHILDREN).ru_maxrss // 1024
        out = r.stdout + r.stderr
        ok = (r.returncode == 0) == want_ok and \
            (needle in out if needle else True) and \
            secs < 300 and rss < 3072
        print(f"limit {name}: rc={r.returncode} {secs:.1f}s "
              f"peak-child-rss<={rss} MiB")
        check(f"N19 {name}", ok,
              f"rc={r.returncode} out={out[-300:]!r}")

    def write(name, src):
        p = tmp / name
        p.write_text(src)
        return p

    # enums at / above 32768
    timed_check("enums-at-32768", write(
        "enums_at.nx",
        "\n".join(f"enum E{i} {{ A{i} }}"
                  for i in range(32768)) + "\nprint(1);\n"), True)
    timed_check("enums-above-32769", write(
        "enums_over.nx",
        "\n".join(f"enum E{i} {{ A{i} }}"
                  for i in range(32769)) + "\nprint(1);\n"),
        False, "enum")
    # callbacks at / above 65536 (check only; may be slow)
    timed_check("callbacks-above-65537", write(
        "cb_over.nx",
        "\n".join(f"callback C{i}(x:int):int;"
                  for i in range(65537)) + "\nprint(1);\n"),
        False, "callback")
    # bindings above 8192
    lines = ["function f():int {"]
    lines += [f"let v{i}:int={i};" for i in range(8193)]
    lines += ["return v0;", "}", "print(f());"]
    timed_check("bindings-above-8193",
                write("bind_over.nx", "\n".join(lines)),
                False, "8192")
    # combined source above 4 MiB
    timed_check("source-above-4MiB", write(
        "big.nx", "//" + "x" * (4 * 1024 * 1024) +
        "\nprint(1);\n"), False, "4 MiB")
    # modules above 256
    d = tmp / "mods"
    d.mkdir(exist_ok=True)
    for i in range(257):
        (d / f"m{i}.nx").write_text(
            f"function v{i}():int {{return {i};}}\n")
    main = d / "main.nx"
    main.write_text("\n".join(f'import "m{i}.nx";'
                              for i in range(257)) +
                    "\nprint(v0());\n")
    timed_check("modules-above-256", main, False, "256")


# ---------- Rocq R1-R6+F1 checked ----------
def rocq_prep(tmp):
    base = ROOT / "formal/rocq"
    need = ["README.md", "CORE_SUBSET.md", "THEOREMS.md",
            "TRUSTED_BASE.md", "check.sh", "_CoqProject"]
    missing = [n for n in need if not (base / n).exists()]
    check("R1 rocq layout present", not missing, str(missing))
    # Same toolchain lookup as check.sh: $NIX_COQC, PATH, then
    # the user-local pinned Coq 8.18 extraction.
    import shutil
    coqc = (os.environ.get("NIX_COQC") or shutil.which("coqc")
            or shutil.which("rocq")
            or str(Path.home()
                   / "workspace/toolchains/coq-8.18/coqc"))
    have_coqc = bool(coqc) and os.access(coqc, os.X_OK)
    r = subprocess.run(["bash", str(base / "check.sh")],
                       capture_output=True, text=True, timeout=900)
    if have_coqc:
        check("Rocq check.sh passes with coqc present, "
              "assumptions closed",
              r.returncode == 0
              and "assumptions closed" in (r.stdout + r.stderr),
              (r.stdout + r.stderr)[-400:])
    else:
        check("Rocq check.sh fails clearly without coqc (exit 3)",
              r.returncode == 3 and "coqc" in
              (r.stdout + r.stderr),
              f"rc={r.returncode} out={r.stdout}{r.stderr}")
    bad = []
    for v in sorted(base.glob("theories/*.v")):
        text = v.read_text()
        if re.search(r"(^|[\s.])(Admitted|Axiom|Parameter|"
                     r"Hypothesis)([\s.]|$)", text, re.M):
            bad.append(str(v))
    check("Rocq no Admitted/Axiom/Parameter/Hypothesis in "
          "theories", not bad, str(bad))
    inv = (base / "INVENTORY.md").read_text()
    m = re.search(r"Assumptions closed: (\d+)/(\d+)", inv)
    check("Rocq inventory: every declaration closed",
          bool(m) and m.group(1) == m.group(2)
          and int(m.group(2)) > 0,
          m.group(0) if m else "no closed line in INVENTORY.md")


def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        clause_map()
        grammar(tmp)
        floating_point(tmp)
        clause_boundaries(tmp)
        generated(tmp)
        formal_inventory(tmp)
        limits(tmp)
        rocq_prep(tmp)
    print(f"phase2_conformance: {checks - len(failures)} passed, "
          f"{len(failures)} failed, {len(skips)} skipped")
    if failures:
        print("FAILURES:", failures)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
