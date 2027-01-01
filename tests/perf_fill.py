# SPDX-License-Identifier: MIT
"""Check guarded bulk byte pushes against a byte-list reference."""
from pathlib import Path
import subprocess
import tempfile

driver = Path(__file__).resolve().parents[1] / "nxc-self"
with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    src = folder / "fill.nx"
    body = []
    calls = []
    expected = []
    for k, byte in enumerate([0,1,127,128,255]):
        body.append(f"""
function fill{k}(n:long long,cap:long long):void {{
    let xs:unsigned char[]=vector(cap);
    push(xs,42);
    for i in range(0,n) {{push(xs,(unsigned char){byte});}}
    print(len(xs));
    for j in range(0,len(xs)) {{print((long long)xs[j]);}}
}}""")
        for n,cap in [(-2,1),(0,1),(1,1),(1,2),(7,8),(8,8),(33,64),(80,4)]:
            calls.append(f"fill{k}({n},{cap});")
            xs = [42]+[byte]*max(0,n)
            expected.extend([len(xs),*xs])
    src.write_text("\n".join(body+calls))
    ir = subprocess.check_output([driver,"ir",src],text=True)
    assert ir.count("call void @llvm.memset.p0.i64(")>=5
    for opt in ("-O0","-O2"):
        exe = folder / ("test"+opt)
        subprocess.run([driver,"build",src,opt,"-o",exe],check=True)
        assert list(map(int,subprocess.check_output([exe]).split()))==expected
        print(opt,"40 fills passed")
    # Preserve effects, start expressions, growth, and trapping casts.
    for lower,body,code,want in [
        ("0","push(xs,1); print(i);",0,[0,1,2,3,4]),
        ("0+1","push(xs,1);",0,[3]),
        ("0","push(xs,(unsigned char)i);",0,[4]),
        ("0","push(xs,(unsigned char)256);",101,[]),
    ]:
        src.write_text("let xs:unsigned char[]=vector(8);\n"
                       f"for i in range({lower},4) {{{body}}}\nprint(len(xs));")
        ir = subprocess.check_output([driver,"ir",src],text=True)
        assert "bytefill" not in ir
        exe = folder/"slow"
        exe.unlink(missing_ok=True)
        subprocess.run([driver,"build",src,"-o",exe],check=True)
        p = subprocess.run([exe],capture_output=True)
        assert p.returncode==code and list(map(int,p.stdout.split()))==want,p
    print("4 fallback cases passed")
