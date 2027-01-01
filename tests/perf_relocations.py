# SPDX-License-Identifier: MIT
"""Exercise the opt-in native ELF link, panic reporting and cache key."""
import os
from pathlib import Path
import platform
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
driver = root / "nxc-self"
if platform.system() != "Linux" or platform.machine() != "x86_64":
    raise SystemExit("needs Linux x86-64 with DT_RELR support")
with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    src = work / "sample.nx"
    src.write_text('let x=(long long)len(arg(1));\nif argc()>2 {\n' +
                   ''.join(f'x=x*3+{i};\n' for i in range(1,129)) +
                   '}\nprint(x);\n')
    def check(exe, packed):
        dyn = subprocess.check_output(["readelf","-d",exe])
        assert (b"(RELR)" in dyn) == packed
        headers = subprocess.check_output(["readelf","-lW",exe])
        assert b"GNU_RELRO" in headers and b"RWE" not in headers
        assert subprocess.check_output([exe,"hello"])==b"5\n"
        p = subprocess.run([exe,"hello","panic"],capture_output=True)
        assert p.returncode==101 and b"arithmetic overflow" in p.stderr
        assert b"sample.nx" in p.stderr
        return exe.stat().st_size
    for linker in ("","cc"):
        sizes = []
        for flag in ("0","1"):
            exe = work / ("app"+linker+flag)
            env = {**os.environ, "NOX_PACK_RELOCS":flag,"NIX_LINKER":linker}
            subprocess.run([driver,"build",src,"-O2","-o",exe],env=env,check=True)
            sizes.append(check(exe,flag=="1"))
        print(linker or "direct","bytes",sizes)
    for i,flag in enumerate(("0","1","1","0")):
        exe = work/f"cached{i}"
        p = subprocess.run([root/"nx","compile","--no-defcache","--cache-dir",
                            work/"cache","build",src,"-O2","-o",exe],
                           env={**os.environ,"NOX_PACK_RELOCS":flag},
                           capture_output=True,check=True)
        check(exe,flag=="1")
        assert p.stderr.startswith(b"cached" if i>=2 else b"compiled"),p.stderr
    print("packed and ordinary cache deliveries passed")
    # With default cache settings, the mode must still reach the
    # system linker on a cold build, even if ir-object is installed.
    exe = work/"default-cache"
    subprocess.run([root/"nx","compile","--cache-dir",work/"fresh",
                    "build",src,"-O2","-o",exe],check=True,
                   env={**os.environ,"NOX_PACK_RELOCS":"1"})
    check(exe,True)
