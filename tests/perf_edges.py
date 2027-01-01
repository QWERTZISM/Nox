# SPDX-License-Identifier: MIT
"""Borrowed prefix/suffix parity, including UTF-8 and word boundaries."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
driver = root / "nxc-self"
with tempfile.TemporaryDirectory() as tmp:
    directory = Path(tmp)
    (directory / "std").symlink_to(root / "std")
    src = directory / "edges.nx"
    exe = directory / "edges"
    lines = ['import "std/string_ops.nx";']
    expected = []
    for n in (0, 1, 3, 4, 5, 7, 8, 9, 15, 16, 17, 64):
        s = "a" * n
        for t, p in [(s, s), (s, s+"b"), ("π"+s, s), (s+"π", "π"),
                     (s, ""), (s+"b", s), ("b"+s, "a"+s)]:
            for op, test in [("str_startswith", t.startswith), ("str_endswith", t.endswith)]:
                lines.append(f'print({op}("{t}","{p}"));')
                expected.append(str(test(p)).lower())
    src.write_text("\n".join(lines))
    subprocess.run([driver, "build", src, "-o", exe], check=True)
    assert subprocess.check_output([exe], text=True).splitlines() == expected
    ir = subprocess.check_output([driver, "ir", src], text=True)
    for op in ("str_startswith", "str_endswith"):
        body = ir.split("define i1 @mini_" + op + "(", 1)[1].split("\n}", 1)[0]
        assert "String$$from" not in body, op
    print(len(expected), "edge checks and allocation IR passed")

# Hit every lane in the first and second blocks, including unaligned
# suffixes, high bytes, and mismatches immediately after a full block.
with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    (folder / "std").symlink_to(root / "std")
    lines = ['import "std/string_ops.nx";']
    want = []
    for m in (15,16,17,31,32,33,48,65):
        edge = "π" + "a" * (m-2)
        for k in range(-1,m):
            changed = edge if k == -1 else edge[:k]+"z"+edge[k+1:]
            for op, t, match in [
                ("str_startswith",changed+"abcd",str.startswith),
                ("str_endswith","abc"+changed,str.endswith),
            ]:
                lines.append(f'print({op}("{t}","{edge}"));')
                want.append(str(match(t,edge)).lower())
    src = folder / "wide.nx"
    src.write_text("\n".join(lines))
    for opt in ("-O0","-O2"):
        exe = folder / ("test"+opt)
        subprocess.run([driver,"build",src,opt,"-o",exe],check=True)
        assert subprocess.check_output([exe],text=True).splitlines()==want
        print(opt,len(want),"wide edge cases passed")
