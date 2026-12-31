#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Seeded semantic fuzzing on well-typed integers, checked against Python."""
import operator
from pathlib import Path
import random
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
rng = random.Random(122000)
ops = [("+", operator.add), ("-", operator.sub), ("*", operator.mul)]
count = 0
with tempfile.TemporaryDirectory() as d:
    src, exe = Path(d)/"case.nx", Path(d)/"out"
    def verify(code, expected, panic=False):
        global count
        src.write_text(code)
        for compiler in ("nixc", "nxc-self"):
            for flag in ("-O0", "-O2"):
                exe.unlink(missing_ok=True)
                cmd = [ROOT/compiler, "build", src, flag, "-o", exe]
                subprocess.run(cmd, check=True, timeout=90)
                p = subprocess.run([exe], capture_output=True, text=True, timeout=15)
                if panic:
                    assert p.returncode == 101 and "arithmetic overflow" in p.stderr, (cmd,code,p)
                else:
                    assert p.returncode == 0 and p.stdout.splitlines() == expected, (cmd,code,p)
                count += 1
    for bits, typ in [(8,"char"),(16,"short"),(32,"int"),(64,"long long")]:
        for unsigned in (False, True):
            kind = ("unsigned " if unsigned else "") + typ
            top = 1 << (bits - int(not unsigned))
            low = 0 if unsigned else -top
            high = top-1
            samples = [(0,"-",0,0),(1,"-",0,1),(high,"*",1,high)]
            while len(samples)<256:
                op, fn = rng.choice(ops)
                a = rng.choice([rng.randint(low,high),0,1,high,low])
                b = rng.choice([rng.randint(0, min(high,255)),0,1,high])
                v = fn(a,b)
                if low <= v <= high:
                    samples.append((a,op,b,v))
            for k in range(0,len(samples),64):
                lines, want = [], []
                for i,(a,op,b,v) in enumerate(samples[k:k+64]):
                    lines.append(f"let r{i}:{kind}={a} {op} {b};print(r{i});")
                    want.append(str(v))
                verify("\n".join(lines),want)
            for a,op,b in [(low,"-",1),(high,"+",1),(high,"*",2)]:
                verify(f"let r:{kind}={a} {op} {b}; print(r);",[],True)
            verify(f"let a:{kind}={low};let b:{kind}=1;print(a-b);",[],True)
            print(kind, "PASS", flush=True)
    # item28-B regression: ULL-max literal as left operand of a
    # binary op with a ULL right operand inside a signed cast
    # (seed rejected it; frontend accepts). Both compilers.
    verify("function f(raw:unsigned long long):long long {"
           "return -(long long)(18446744073709551615-raw)-1;}"
           "print(f(18446744073709551615));"
           "print(f(9223372036854775808));",
           ["-1", "-9223372036854775808"])
    print("ull-literal-left-operand PASS", flush=True)
print(count, "compiled runs, 2048 in-range cases and 32 overflow programs per compiler/optimization pair")
