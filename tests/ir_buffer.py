#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""IR accumulation grows dynamically; no fixed 16 MiB cap.

Regression: bootstrap/bridge.c bridge_append rejected IR past
16 MiB ("IR buffer exhausted"), so a large legitimate program
(the OurBit bot: ~1.3 MB source, ~21.8 MB IR) could not build
at all even though the buffer already realloc-doubled. The
buffer now grows without an arbitrary cap (failure means
genuine OOM); the ir-object recovery reader grows the same
way. This suite generates 3,000 small functions (~0.4 MB
source, >16 MiB IR), proves the IR really passes the old cap,
builds and runs the program, and feeds the same IR through
ir-object when present.
"""
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
IR_OBJECT = ROOT / "ir-object"
OLD_CAP = 16 * 1024 * 1024
checks = 0
failures = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")


def expected(i, x):
    a = x + i
    b = a * 3 + 1
    c = b - a
    d = c * 7 - b
    d = d - 1 if d > i else d + 2
    return d + a + b + c


def main():
    lines = []
    for i in range(3000):
        lines.append(f"function f{i}(x:int):int {{")
        lines.append(f" let a=x+{i}; let b=a*3+1; let c=b-a; let d=c*7-b;")
        lines.append(f" if d>{i} {{ d=d-1; }} else {{ d=d+2; }}")
        lines.append(" return d+a+b+c;")
        lines.append("}")
    lines.append("print(f0(1)+f2999(2));")
    want = f"{expected(0, 1) + expected(2999, 2)}\n"
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        src = tmp / "bigir.nx"
        src.write_text("\n".join(lines))
        # The streamed IR must really pass the old cap, or
        # this suite proves nothing.
        r = subprocess.run([FRONTEND, "ir", str(src)],
                           capture_output=True, timeout=300, cwd=ROOT)
        check("ir-past-old-cap",
              r.returncode == 0 and len(r.stdout) > OLD_CAP,
              f"rc={r.returncode} ir={len(r.stdout)} cap={OLD_CAP}")
        exe = tmp / "bigir"
        r = subprocess.run([FRONTEND, "build", str(src), "-O0",
                            "-o", str(exe)],
                           capture_output=True, text=True,
                           timeout=300, cwd=ROOT)
        check("build-past-old-cap", r.returncode == 0,
              f"rc={r.returncode} out={(r.stdout + r.stderr)[:300]!r}")
        if r.returncode == 0:
            q = subprocess.run([str(exe)], capture_output=True,
                               text=True, timeout=60)
            check("run-past-old-cap",
                  q.returncode == 0 and q.stdout == want,
                  f"rc={q.returncode} out={q.stdout!r} want {want!r}")
        if IR_OBJECT.exists():
            ll = tmp / "bigir.ll"
            # Re-emit IR to a file for the recovery tool.
            with open(ll, "wb") as fh:
                q = subprocess.run([FRONTEND, "ir", str(src)],
                                   stdout=fh, timeout=300, cwd=ROOT)
            obj = tmp / "bigir.o"
            r = subprocess.run([str(IR_OBJECT), str(ll), str(obj)],
                               capture_output=True, text=True,
                               timeout=300, cwd=ROOT)
            check("ir-object-past-old-cap",
                  q.returncode == 0 and r.returncode == 0
                  and obj.exists() and obj.stat().st_size > 0,
                  f"rc={r.returncode} out={(r.stdout + r.stderr)[:300]!r}")
    print(f"ir_buffer checks={checks} fails={len(failures)}")
    for failure in failures:
        print("FAIL", failure)
    raise SystemExit(1 if failures else 0)


if __name__ == "__main__":
    main()
