#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Closure call benchmark (0.77): callback vs manual environment
class vs inferred closure vs erased named closure, plus creation
cost. Not part of `make test` (timing); run manually:

    python3 tests/bench_closures.py [driver]

Each program runs the same checked-arithmetic loop and prints the
same sum; medians of 5 runs are reported as ns/call. Erased
creation includes one heap environment allocation and cleanup;
inferred creation is inline with no allocation.
"""
import os, statistics, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DRIVER = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "nxc-self")
N = 20000000
CREATE_N = 1000000

CALL = {
    "callback": """
callback Counter():int;
static let state:int=0;
function next():int { state=state+1; return state; }
function next2():int { state=state+1; return state; }
let f=Counter(next);
if argc()==999 { f=Counter(next2); }
let total:long long=0;
for i in range(0,%d) { total=total+(long long)invoke(f); }
print(total);
""" % N,
    "manual class": """
class Env { public let n:int; public constructor(b:int){self.n=b;}
    public function call():int { self.n=self.n+1; return self.n; } }
let f=Env(0);
let total:long long=0;
for i in range(0,%d) { total=total+(long long)f.call(); }
print(total);
""" % N,
    "inferred closure": """
let n:int=0;
let f=closure mut [copy n:int] ():int { n=n+1; return n; };
let total:long long=0;
for i in range(0,%d) { total=total+(long long)f(); }
print(total);
""" % N,
    "erased closure": """
closure mut Counter():int;
let n:int=0;
let f:Counter=closure mut [copy n:int] ():int { n=n+1; return n; };
if argc()==999 {
    let m:int=0;
    f=closure mut [copy m:int] ():int { m=m+1; return m; };
}
let total:long long=0;
for i in range(0,%d) { total=total+(long long)f(); }
print(total);
""" % N,
}

CREATE = {
    "inferred create+call": """
let base:int=40;
let total:long long=0;
for i in range(0,%d) {
    let f=closure [copy base:int] (x:int):int { return x+base; };
    total=total+(long long)f((int)i);
}
print(total);
""" % CREATE_N,
    "erased create+call": """
closure Adder(x:int):int;
let base:int=40;
let total:long long=0;
for i in range(0,%d) {
    let f:Adder=closure [copy base:int] (x:int):int { return x+base; };
    total=total+(long long)f((int)i);
}
print(total);
""" % CREATE_N,
}

def bench(tmp, name, src, count):
    src_path = tmp / "bench.nx"; src_path.write_text(src)
    exe = tmp / "bench"
    if exe.exists(): exe.unlink()
    r = subprocess.run([DRIVER, "build", str(src_path), "-O2", "-o", str(exe)],
                       capture_output=True, text=True, timeout=120, cwd=ROOT)
    assert r.returncode == 0, (name, r.stdout, r.stderr)
    times = []
    out = None
    for _ in range(5):
        start = time.perf_counter()
        q = subprocess.run([str(exe)], capture_output=True, text=True, timeout=120)
        times.append(time.perf_counter() - start)
        assert q.returncode == 0, (name, q.returncode, q.stdout, q.stderr)
        out = q.stdout.strip()
    median = statistics.median(times)
    print(f"{name:24s} median {median*1000:8.1f} ms  {median/count*1e9:6.2f} ns/op  sum={out}")
    return out

def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        sums = {bench(tmp, name, src, N) for name, src in CALL.items()}
        assert len(sums) == 1, sums
        sums = {bench(tmp, name, src, CREATE_N) for name, src in CREATE.items()}
        assert len(sums) == 1, sums

if __name__ == "__main__":
    main()
