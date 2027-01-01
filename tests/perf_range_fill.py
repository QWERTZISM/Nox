# SPDX-License-Identifier: MIT
"""Guarded integer pushes, fallback effects, and ordered reductions."""
from pathlib import Path
import subprocess
import tempfile

driver = Path(__file__).resolve().parents[1] / "nxc-self"
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    src = root / "ranges.nx"
    bodies, calls, expected = [], [], []
    for k, kind in enumerate(("int", "long long", "long long", "long long")):
        item = ("0","0","i","12345")[k]
        bodies.append(f"""
function fill{k}(n:long long,cap:long long):void {{
    let xs:{kind}[]=vector(cap);
    push(xs,17);
    for i in range(0,n) {{push(xs,{item});}}
    push(xs,23);
    print(len(xs));
    for j in range(0,len(xs)) {{print(xs[j]);}}
}}""")
        for n in (-1, 0, 1, 2, 7, 8, 15, 16, 33, 257):
            for cap in (0, 1, max(1,n), max(1,n+1), 300):
                calls.append(f"fill{k}({n},{cap});")
                values = [17]+[i if k == 2 else int(item) for i in range(n)]+[23]
                expected.extend([len(values), *values])
    src.write_text("\n".join(bodies+calls))
    ir = subprocess.check_output([driver, "ir", src], text=True)
    assert "indexfill" in ir and ir.count("call void @llvm.memset.p0.i64(") >= 2
    for level in ("-O0", "-O2"):
        exe = root / level
        subprocess.run([driver,"build",src,level,"-o",exe],check=True)
        assert list(map(int,subprocess.check_output([exe]).split())) == expected
        print(level, len(calls), "range cases passed")

    # Keep the original loop when item evaluation can observe the prefix,
    # trap, or produce effects. Check the first failing iteration as well.
    for name, lower, body, code, want in [
        ("start", "1", "push(xs,i);", 0, [1,2,3]),
        ("prefix", "0", "push(xs,(long long)len(xs));", 0, [0,1,2,3]),
        ("effect", "0", "push(xs,i); print(i);", 0, [0,1,2,3]*2),
        ("overflow", "0", "push(xs,9223372036854775807+i);", 101, []),
        ("break", "0", "push(xs,i); break;", 0, [0]),
    ]:
        src.write_text("let xs:long long[]=vector(8);\n"
                       f"for i in range({lower},4) {{{body}}}\n"
                       "for j in range(0,len(xs)){print(xs[j]);}")
        ir = subprocess.check_output([driver,"ir",src],text=True)
        assert "wordfill" not in ir
        for opt in ("-O0","-O2"):
            exe = root / (name+opt)
            subprocess.run([driver,"build",src,opt,"-o",exe],check=True)
            result = subprocess.run([exe],capture_output=True)
            assert result.returncode == code and list(map(int,result.stdout.split())) == want, result

    # SIMD reassociation would change the result of this ordered sum.
    src.write_text("""
let xs:double[]=vector(8);
push(xs,10000000000000000.0);
push(xs,1.0);
push(xs,-10000000000000000.0);
push(xs,1.0);
for k in range(0,4){push(xs,0.0);}
let total=0.0;
for i in range(0,len(xs)){total=total+xs[i];}
print((long long)total);
""")
    for opt in ("-O0","-O2"):
        exe = root / ("ordered"+opt)
        subprocess.run([driver,"build",src,opt,"-o",exe],check=True)
        assert subprocess.check_output([exe]).strip() == b"1"
    print("Fallback effects, overflow and ordered sums passed")

    # The fast path must not skip the type checker or hide an invalid body.
    src.write_text("let xs:int[]=vector(8); for i in range(0,8){push(xs,0); push(xs,true);}")
    invalid = subprocess.run([driver,"check",src],capture_output=True)
    assert invalid.returncode != 0 and b"error:" in invalid.stdout+invalid.stderr
    src.write_text("""
let xs:long long[]=vector(0);
for i in range(0,0){push(xs,i);}
for i in range(0,0){push(xs,0);}
print(len(xs));
""")
    for opt in ("-O0","-O2"):
        exe = root / ("empty"+opt)
        subprocess.run([driver,"build",src,opt,"-o",exe],check=True)
        assert subprocess.check_output([exe]).strip() == b"0"
