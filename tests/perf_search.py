# SPDX-License-Identifier: MIT
"""Compare Nox byte search against an independent first-match oracle."""
from pathlib import Path
import itertools
import random
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
driver = root / "nxc-self"
rng = random.Random(2026)
words = ["".join(chars) for n in range(5) for chars in itertools.product("ab", repeat=n)]
pairs = list(itertools.product(words, words))
for _ in range(160):
    text = "".join(rng.choices("abcπ", k=rng.randrange(64)))
    start = rng.randrange(len(text) + 1)
    pairs.append((text, text[start:start+rng.randrange(16)]))
pairs += [("a"*1024+"b", "a"*64+"b"), ("ππ🙂", "🙂"), ("ababa", "aba")]
with tempfile.TemporaryDirectory() as tmp:
    directory = Path(tmp)
    (directory / "std").symlink_to(root / "std")
    for start in range(0, len(pairs), 120):
        batch = pairs[start:start+120]
        src = directory / "find.nx"
        exe = directory / f"find{start}"
        src.write_text('import "std/strings.nx";\n' +
                       "".join(f'print(find_text("{s}","{p}"));\n' for s,p in batch))
        subprocess.run([driver, "build", src, "-o", exe], check=True)
        actual = subprocess.check_output([exe], text=True).splitlines()
        assert actual == [str(s.encode().find(p.encode())) for s,p in batch]
    print(len(pairs), "byte search cases passed")

# Exercise both boundaries of every lane, a false candidate before a
# match, high bytes, and blocks with all 32 mask bits set. Never force
# AVX2 on unsupported hardware. Restrict dispatch in temporary sources.
cases = []
for k in range(68):
    for pattern in ("z", "aba", "π🙂", "aa", "b"*32+"a"):
        cases.append(("x"*k+pattern+"y"*33+pattern, pattern))
    cases += [("a"*k+"b"+"a"*65, "aba"), ("a"*k, "aaaab"), ("a"*k, "aaaa")]
with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    for dep in ["text.nx", "cpu.nx"]:
        (folder / dep).symlink_to(root / "std" / dep)
    original = (root / "std/strings.nx").read_text()
    source = folder / "boundary.nx"
    source.write_text('import "strings.nx";\n' +
                      "".join(f'print(find_text("{s}","{p}"));\n' for s,p in cases))
    expected = [str(s.encode().find(p.encode())) for s,p in cases]
    for mode, impl in [
        ("native", original),
        ("sse2", original.replace("cpu_has_avx2()", "false")),
        ("scalar", original.replace("target_is_x86_64()", "false")),
    ]:
        assert mode == "native" or impl != original
        (folder / "strings.nx").write_text(impl)
        for opt in ["-O0", "-O2"]:
            exe = folder / (mode + opt)
            subprocess.run([driver,"build",source,opt,"-o",exe],check=True)
            got = subprocess.check_output([exe],text=True).splitlines()
            assert got == expected, (mode,opt)
            print(mode,opt,len(cases),"search boundaries passed")
