# SPDX-License-Identifier: MIT
"""Compare two drivers on fresh and partially full integer vectors."""
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

before, after = map(Path.resolve, map(Path, sys.argv[1:]))
size, rounds = 1_000_000, 30
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    src = root / "bench.nx"
    for item in ("i", "0", "12345", "(i*17+r)%997"):
        src.write_text(f"""
function checksum(n:long long):long long {{
    let total=0;
    for r in range(0,{rounds}) {{
        let xs:long long[]=vector(n+1);
        push(xs,17);
        for i in range(0,n) {{push(xs,{item});}}
        for k in range(0,len(xs)) {{total=total+xs[k];}}
    }}
    return total;
}}
print(checksum({size}));
""")
        expected = 17*rounds
        if item == "i":
            expected += rounds*size*(size-1)//2
        elif item.isdigit():
            expected += rounds*size*int(item)
        else:
            periods, tail = divmod(size,997)
            expected += rounds*periods*997*996//2
            expected += sum((i*17+r)%997 for i in range(tail) for r in range(rounds))
        samples = {}
        for tag, compiler in (("before",before),("after",after)):
            exe = root / tag
            exe.unlink(missing_ok=True)
            subprocess.run([compiler,"build",src,"-O2","-o",exe],check=True)
            samples[exe] = []
        for iteration in range(9):
            for exe in list(samples)[::(-1 if iteration%2 else 1)]:
                start = time.perf_counter_ns()
                result = subprocess.check_output([exe])
                elapsed = (time.perf_counter_ns()-start)/1e6
                assert int(result)==expected
                if iteration:
                    samples[exe].append(elapsed)
        print(item,{e.name:round(statistics.median(t),2) for e,t in samples.items()})
