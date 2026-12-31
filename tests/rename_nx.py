#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""0.90 rename std/py -> std/nx; alias removed in 0.96.

The old std:py/ import (and a relative path canonicalizing
under std/py/) was a deprecated alias through 0.95 and is now
rejected with a message naming the std:nx/ replacement. The
new spelling builds silently. Shipped layout pinned here.
"""
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DRIVER = str(ROOT / "nxc-self")
checks = 0
failures = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")


def run(args, cwd):
    return subprocess.run(args, capture_output=True, text=True,
                          timeout=120, cwd=cwd)


check("std/nx exists", (ROOT / "std/nx/json.nx").is_file())
check("std/py gone", not (ROOT / "std/py").exists())
check("std/nx_host exists",
      (ROOT / "std/nx_host.c").is_file()
      and (ROOT / "std/nx_host/common.inc").is_file())
check("std/py_host gone",
      not (ROOT / "std/py_host").exists()
      and not (ROOT / "std/py_host.c").exists())

BODY = 'let r=json_loads("{\\"a\\": 1}");print(r.is_ok());\n'
with tempfile.TemporaryDirectory() as d:
    tmp = Path(d)
    shutil.copytree(ROOT / "std", tmp / "std",
                    ignore=shutil.ignore_patterns("*.o"))
    src = tmp / "t.nx"
    src.write_text('import "std:nx/json";\n' + BODY)
    r = run([DRIVER, "ir", str(src)], ROOT)
    check("new spelling builds", r.returncode == 0,
          (r.stdout + r.stderr)[:300])
    check("new spelling silent",
          "deprecated" not in r.stderr
          and "alias removed" not in r.stderr, r.stderr[:200])
    for label, spelling in [
            ("old", 'import "std:py/json";\n'),
            ("old-relative", 'import "std/py/json.nx";\n')]:
        src.write_text(spelling + BODY)
        r = run([DRIVER, "ir", str(src)], ROOT)
        check(f"{label} spelling rejected",
              r.returncode != 0
              and "alias removed in 0.96" in (r.stdout + r.stderr)
              and ("std:nx" in (r.stdout + r.stderr)
                   or "std/nx" in (r.stdout + r.stderr)),
              (r.stdout + r.stderr)[:300])
    # Invalid old spelling still rejected.
    src.write_text('import "std:py//json";\nprint(1);\n')
    r = run([DRIVER, "ir", str(src)], ROOT)
    check("invalid old spelling rejected", r.returncode != 0,
          (r.stdout + r.stderr)[:300])

if failures:
    print(f"{checks - len(failures)}/{checks} rename-nx checks passed")
    for failure in failures:
        print("FAIL", failure)
    raise SystemExit(1)
print(checks, "rename-nx checks passed")
