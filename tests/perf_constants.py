# SPDX-License-Identifier: MIT
"""Check power-of-two lowering, unit identities and signed traps."""
from pathlib import Path
import subprocess
import tempfile

driver = Path(__file__).resolve().parents[1] / "nxc-self"
with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    src = work / "units.nx"
    funcs, calls, expected = [], [], []
    for unsigned in (False, True):
        values = [0,1,2,63,64,65,2**31+1,2**63-1]
        if unsigned:
            values += [2**63,2**64-1]
        else:
            values += [-1,-65,-(2**63)+1]
        for d in ([1,2,4,64,256,65536,3] if unsigned else [1,-1,8,-8,3]):
            for op in ("/","%"):
                name = "op"+str(len(funcs))
                ty = "unsigned long long" if unsigned else "long long"
                funcs.append(f"function {name}(x:{ty}):{ty} {{return x{op}({d});}}")
                for x in values:
                    q = abs(x)//abs(d)
                    if (x<0)!=(d<0):
                        q = -q
                    calls.append(f"print({name}({x}));")
                    expected.append(q if op=="/" else x-q*d)
    src.write_text("\n".join(funcs+calls))
    ir = subprocess.check_output([driver,"ir",src],text=True)
    def body(i):
        return ir.split(f"@mini_op{i}(",1)[1].split("\n}",1)[0]
    assert "lshr i64" in body(16) and ", 6" in body(16)
    assert "and i64" in body(17) and ", 63" in body(17)
    assert "udiv i64" in body(22) and "sdiv i64" in body(4)
    for opt in ("-O0","-O2"):
        exe = work/("test"+opt)
        subprocess.run([driver,"build",src,opt,"-o",exe],check=True)
        assert list(map(int,subprocess.check_output([exe]).split()))==expected
        print(opt,len(expected),"results passed")
        for op in ("/","%"):
            src2 = work / "trap.nx"
            src2.write_text("function trap(x:long long):long long {return x"+op+
                            "(-1);}\nprint(trap(-9223372036854775807-1));")
            exe.unlink()
            subprocess.run([driver,"build",src2,opt,"-o",exe],check=True)
            p = subprocess.run([exe],capture_output=True)
            assert p.returncode==101 and b"division overflow" in p.stderr

    # Largest in-width powers of two, and sign handling at byte width.
    src.write_text("""
function small(x:unsigned char):unsigned char {return x/128;}
function shorts(x:unsigned short):unsigned short {return x%32768;}
function words(x:unsigned int):unsigned int {return x/2147483648;}
function signed_small(x:signed char):signed char {return x/(-1);}
print((long long)small(255));
print((long long)shorts(65535));
print((long long)words(4294967295));
print((long long)signed_small(-127));
""")
    for opt in ("-O0","-O2"):
        exe = work/("width"+opt)
        subprocess.run([driver,"build",src,opt,"-o",exe],check=True)
        assert subprocess.check_output([exe]).split()==[b"1",b"32767",b"1",b"127"]
    print("narrow-width identities passed")
