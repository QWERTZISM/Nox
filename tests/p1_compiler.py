#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compile-time memory regression (0.122 P1 tranche).

300 functions with 30 checked operations each create 9,000
panic sites. The panic intern table used to be 8
whole-string buckets: every prepend retained a copy of the
bucket in the text arena, ~513 MiB of copies, and IR
compilation peaked at 673 MiB. Segmented buckets
(tail/chunks/big in bootstrap/tables.nx) keep retained
copies near-linear; the same compile peaks near 243 MiB
(shared-box measurement). The bound below is generous for
contention but far under the quadratic peak. Site count
pins that deduplication/indices are unchanged.
"""
import os
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
checks = 0
failures = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")


def synthetic(functions):
    out = []
    for i in range(functions):
        out.append(f"function f{i}(x:long long):long long {{")
        out.append("let s:long long=x;")
        for j in range(10):
            out.append(
                f"let a{j}:long long=s+{j + 1}; s=s+a{j}; "
                f"if s>{1000 + j} {{ s=s-{j + 1}; }}")
        out.append("return s; }")
    out.append("print(f0(1));")
    return "\n".join(out) + "\n"


def measure_ir(src, out_path):
    start = time.time()
    pid = os.fork()
    if pid == 0:
        fd = os.open(out_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
        os.dup2(fd, 1)
        os.chdir(ROOT)
        os.execv(str(ROOT / "nxc-self"),
                 ["nxc-self", "ir", str(src)])
    _, status, usage = os.wait4(pid, 0)
    return (os.waitstatus_to_exitcode(status), time.time() - start,
            usage.ru_maxrss / 1024)


def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        src = tmp / "many.nx"
        src.write_text(synthetic(300))
        ir = tmp / "many.ll"
        rc, wall, rss = measure_ir(src, ir)
        text = ir.read_text() if ir.exists() else ""
        sites = text.count("\n@nix.panic.site")
        check("300-function IR compiles", rc == 0, f"rc={rc}")
        check("panic site count unchanged", sites == 9000,
              f"sites={sites}")
        check("300-function IR peak RSS bounded", rss < 400,
              f"rss={rss:.1f}MiB wall={wall:.2f}s")
        print(f"p1_compiler: 300 functions IR {wall:.2f}s "
              f"peak RSS {rss:.1f}MiB sites={sites}")
    print(f"p1_compiler: {checks} checks, {len(failures)} failures")
    for failure in failures:
        print("FAIL", failure)
    raise SystemExit(1 if failures else 0)


if __name__ == "__main__":
    main()
