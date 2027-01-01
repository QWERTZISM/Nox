# SPDX-License-Identifier: MIT
"""Compare with a built baseline tree. Run from the current checkout."""
import hashlib
import importlib.util
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import tracemalloc

if len(sys.argv) != 2:
    raise SystemExit("usage: python3 tests/bench_units.py BASELINE_ROOT")
roots = [Path(sys.argv[1]).resolve(), Path(__file__).resolve().parents[1]]
expected = b"42\n20\nfalse\n2\n4\n20\ntrue\n42\n"
with tempfile.TemporaryDirectory() as temp:
    projects = [Path(temp)/str(i)/"geometry" for i in range(2)]
    for project in projects:
        shutil.copytree(roots[1]/"examples/modules33", project,
                        ignore=shutil.ignore_patterns("build"))
    for case in ("project","split","rebuild","private","interface"):
        flags = [] if case=="project" else ["--separate"]
        if case=="rebuild":
            flags.append("--rebuild")
        timings = [[],[]]
        for i in range(12):
            for j in ([0,1] if i%2==0 else [1,0]):
                project = projects[j]
                src = project/"src/geo.nx"
                if case=="private":
                    body = src.read_text()
                    src.write_text(body.replace("Point(x,OFFSET)", " Point(x,OFFSET)"))
                if case=="interface":
                    with src.open("a") as f:
                        f.write("// comment retained by typed scanner\n")
                start = time.perf_counter()
                p = subprocess.run([roots[j]/"nx","build",*flags],cwd=project,
                                   check=True,capture_output=True)
                timings[j].append((time.perf_counter()-start)*1000)
                if case=="private":
                    assert p.stderr.count(b"compiled ")==1, p.stderr
                exe = project/"build"/("geometry.split" if flags else "geometry")
                assert subprocess.check_output([exe])==expected
        print(case,"median ms",*(round(statistics.median(t[1:]),2) for t in timings),flush=True)

    src = Path(temp)/"example.nx"
    src.write_text("".join(f"function op{i}(x:int):int {{return x+{i};}}\n" for i in range(512))
                   +"".join(f"print(op{i}(2));\n" for i in range(512)))
    ir = subprocess.check_output([roots[1]/"nxc-self","ir",src],text=True)
    hashes = []
    for folder in roots:
        spec = importlib.util.spec_from_file_location("d",folder/"tools/tooling/defcache.py")
        d = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(d)
        mod = d._Module(ir)
        live = d._reachable(mod)
        h = hashlib.sha256()
        tracemalloc.start()
        for name,text in d._units(mod,*live):
            h.update(text.encode())
        print("unit generation peak bytes",tracemalloc.get_traced_memory()[1])
        tracemalloc.stop()
        hashes.append(h.hexdigest())
    assert hashes[0]==hashes[1], hashes
    print("normalized IR",hashes[0])
