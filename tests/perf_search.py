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
