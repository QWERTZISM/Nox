#!/usr/bin/env python3
"""Guard-budget relief proof (0.107).

Dense legitimate inputs past the old caps (1 MiB combined
source, 64 modules, 524,288 indexing tokens, 2,048 bindings
per body, 8,192 enums) compile and run; adversarial inputs
past the new caps (4 MiB, 256 modules, 8,192 bindings,
32,768 enums) reject with a located diagnostic naming the
budget, within time and memory bounds -- no OOM, no hang.
Peak child RSS is reported per case (monotonic max).
"""
import os
import resource
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
checks = 0
failures = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")


def build(tmp, name, src=None, entry=None):
    if entry is None:
        entry = tmp / f"{name}.nx"
        entry.write_text(src)
    exe = tmp / name
    if exe.exists():
        exe.unlink()
    started = time.time()
    r = subprocess.run([FRONTEND, "build", str(entry), "-O2",
                        "-o", str(exe)], capture_output=True,
                       text=True, timeout=600, cwd=ROOT)
    secs = time.time() - started
    rss = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss // 1024
    print(f"guard {name}: rc={r.returncode} {secs:.1f}s "
          f"peak-child-rss<={rss} MiB")
    return r, exe, secs, rss


def dense(tmp, name, src, expected, entry=None):
    r, exe, secs, rss = build(tmp, name, src, entry)
    if r.returncode != 0:
        check(name, False, (r.stdout + r.stderr)[-300:])
        return
    q = subprocess.run([str(exe)], capture_output=True,
                       text=True, timeout=60)
    check(name, q.stdout.strip() == expected and secs < 300
          and rss < 3072,
          f"out={q.stdout!r} secs={secs:.1f} rss={rss}")


def adversarial(tmp, name, src, needle, entry=None):
    r, exe, secs, rss = build(tmp, name, src, entry)
    out = r.stdout + r.stderr
    check(name, r.returncode != 0 and needle in out
          and ": error: " in out and secs < 180 and rss < 3072,
          f"rc={r.returncode} secs={secs:.1f} rss={rss} "
          f"out={out[-300:]!r}")


def modules(tmp, n):
    d = tmp / f"mods{n}"
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir()
    for i in range(n):
        if i == 0:
            src = "function v0():int {return 1;}\n"
        else:
            src = (f'import "m{i-1}.nx";\n'
                   f"function v{i}():int {{return v{i-1}()+1;}}\n")
        (d / f"m{i}.nx").write_text(src)
    main = d / "main.nx"
    main.write_text(f'import "m{n-1}.nx";\nprint(v{n-1}());\n')
    return main


def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        lines = ["function main():int {", "let s:int=0;"]
        for i in range(3000):
            lines.append(f"let v{i}:int={i};s=s+v{i};")
        lines += ["return s;", "}", "print(main());"]
        dense(tmp, "dense-bindings-3000", "\n".join(lines),
              "4498500")
        lines = [f"enum E{i} {{ A{i}, B{i} }}"
                 for i in range(9000)]
        lines.append("print(42);")
        dense(tmp, "dense-enums-9000", "\n".join(lines), "42")
        dense(tmp, "dense-modules-100", None, "100",
              entry=modules(tmp, 100))
        # >1 MiB combined source and >524,288 indexing
        # tokens (30k enums ~330k tokens + 30k callbacks
        # ~270k tokens), both past the old caps.
        lines = [f"enum E{i} {{ A{i}, B{i}, C{i} }}"
                 for i in range(30000)]
        lines += [f"callback C{i}(x:int,y:int):int;"
                  for i in range(30000)]
        lines.append("print(42);")
        src = "\n".join(lines)
        assert len(src) > 1048576
        dense(tmp, "dense-source-tokens", src, "42")
        lines = ["function main():int {"]
        for i in range(9000):
            lines.append(f"let v{i}:int={i};")
        lines += ["return v0;", "}", "print(main());"]
        adversarial(tmp, "adv-bindings-9000", "\n".join(lines),
                    "per-function binding budget exceeded "
                    "(8192 bindings)")
        lines = [f"enum E{i} {{ A{i}, B{i}, C{i} }}"
                 for i in range(40000)]
        lines.append("print(42);")
        adversarial(tmp, "adv-enums-40000", "\n".join(lines),
                    "enum type budget exceeded (32768)")
        adversarial(tmp, "adv-modules-300", None,
                    "module limit exceeded (256 modules)",
                    entry=modules(tmp, 300))
        src = ("//" + "x" * 100 + "\n") * 43000 + "print(42);\n"
        assert len(src) > 4194304
        adversarial(tmp, "adv-source-4mib", src,
                    "exceeds 4 MiB combined source")
    if failures:
        for failure in failures:
            print("FAIL", failure)
        raise SystemExit(1)
    print(f"guard_budgets: {checks} PASS, 0 skipped")


if __name__ == "__main__":
    main()
