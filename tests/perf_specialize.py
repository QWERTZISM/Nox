# SPDX-License-Identifier: MIT
"""Compare checked power-of-two products and generic calls against integers."""
from pathlib import Path
import subprocess
import tempfile

driver = Path(__file__).resolve().parents[1] / "nxc-self"
with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp) / "arithmetic.nx"
    exe = Path(tmp) / "product"
    declarations = ["function id<T>(x:T):T {return x;}"]
    calls, expected, traps = [], [], []
    for width, ty in [(8,"char"), (16,"short"), (32,"int"), (64,"long long")]:
        for k in sorted({1, 3, min(width-1, 31)}):
            name = f"scale{width}by{k}"
            factor = 1 << k
            limit = ((1 << width)-1)//factor
            expr = f"x*{factor}" if k != 1 else "2*x"
            declarations.append(f"function {name}(x:unsigned {ty}):unsigned {ty} {{return {expr};}}")
            for x in (0, 1, limit-1, limit):
                calls.append(f"print((unsigned long long){name}({x}));")
                expected.append(x*factor)
            traps.append(f"print((unsigned long long){name}({limit+1}));")
    for ty in ("int","int","long long","int","long long"):
        calls.append(f"print(id<{ty}>(42));")
        expected.append(42)
    src.write_text("\n".join(declarations+calls))
    ir = subprocess.check_output([driver,"ir",src],text=True)
    assert ir.count("define i32 @mini_id$c(")==ir.count("define i64 @mini_id$v(")==1
    for width in (8,16,32,64):
        body = ir.split(f"@mini_scale{width}by3(",1)[1].split("\n}",1)[0]
        assert f"shl i{width}" in body and f"icmp ugt i{width}" in body, body
    for opt in ("-O0","-O2"):
        def build(path):
            exe.unlink(missing_ok=True)
            subprocess.run([driver,"build",path,opt,"-o",exe],check=True)
            return subprocess.run([exe],capture_output=True)
        result = build(src)
        assert result.returncode == 0 and list(map(int,result.stdout.split())) == expected
        trap = src.with_name("overflow.nx")
        for call in traps:
            trap.write_text("\n".join(declarations+[call]))
            p = build(trap)
            assert p.returncode == 101 and b"arithmetic overflow" in p.stderr, (call,p)
        print(opt, len(expected), "values and", len(traps), "overflow checks passed")
    src.write_text("function id<T>(x:T):T {return x;} print(id<int>(1)); print(id<int>(false));")
    assert subprocess.run([driver,"check",src],capture_output=True).returncode != 0
