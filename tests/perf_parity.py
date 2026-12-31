# SPDX-License-Identifier: MIT
"""Semantic controls plus advisory timings. Run from a built checkout."""
import hashlib
import random
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DRIVER = ROOT / "nxc-self"


def run(*cmd, expected=0):
    p = subprocess.run(cmd, cwd=work, capture_output=True, timeout=90)
    if p.returncode != expected:
        raise RuntimeError((cmd, p.returncode, p.stderr[:500], p.stdout[:500]))
    return p


def measure(label, action, repeats=5):
    samples = []
    for _ in range(repeats):
        start = time.perf_counter_ns()
        action()
        samples.append((time.perf_counter_ns() - start) / 1e6)
    print(f"{label}: median {statistics.median(samples):.3f} ms ({repeats} runs)")


def parity():
    rng = random.Random(1203)
    args = [rng.randrange(-10000, 10000) for _ in range(32)]
    for delta in (3, 17):
        (work / "lib.nx").write_text(
            f"namespace mathlib; public function calc(x:int):int {{return x*7+{delta};}}\n")
        (work / "app.nx").write_text('import "lib.nx" as lib;\n' +
            "".join(f"print(lib::calc({x}));\n" for x in args))
        want = "".join(f"{x*7+delta}\n" for x in args).encode()
        (work / "clean").unlink(missing_ok=True)
        run(DRIVER, "build", "app.nx", "-o", "clean")
        clean = (work / "clean").read_bytes()
        if run("./clean").stdout != want:
            raise AssertionError("clean result")
        def cached(status=b"cached"):
            p = run(ROOT / "nx", "compile", "--no-defcache", "--cache-dir", "cache",
                    "build", "app.nx", "-o", "warm")
            if not p.stderr.startswith(status):
                raise AssertionError(p.stderr)
        cached(b"compiled")
        cold = (work / "warm").read_bytes()
        measure("warm build", cached)
        if cold != clean or (work / "warm").read_bytes() != clean or run("./warm").stdout != want:
            raise AssertionError("clean/cold/warm mismatch")
    print("last clean sha256", hashlib.sha256(clean).hexdigest())


def search():
    text = "a" * 4096 + "b"
    needle = "aaaaab"
    (work / "scan.nx").write_text('import "std/strings.nx";\n' +
        """function scan(t:string, s:string):long long {
    let sum=0;
    for i in range(0,200) {sum=sum+find_text(t,s);}
    return sum;
}
""" + f'print(scan("{text}","{needle}"));\n')
    def build():
        (work / "scan").unlink(missing_ok=True)
        run(DRIVER, "build", "scan.nx", "-o", "scan")
    measure("direct build", build, 3)
    def execute():
        if run("./scan").stdout != f"{text.find(needle)*200}\n".encode():
            raise AssertionError("search result")
    measure("late byte match including startup", execute)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / "std").symlink_to(ROOT / "std")
        parity()
        search()
