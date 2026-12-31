#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Race report tool (0.92): build a Nox program with
--race (LLVM ThreadSanitizer instrumentation on the
emitted code) and report data races, the runtime half of
the race story (compile-time half: Send/Sync proof).

Usage: python3 tools/race_report.py [--json] [--timeout S]
       program.nx [program-args...]

Exit codes: 0 clean, 1 race reported (or program failed),
2 tool/toolchain unavailable (labelled, never a pass).
Instrumentation covers Nox code; the C seams are linked
uninstrumented but their pthread/mutex operations are
intercepted, so synchronization through them is modelled.
Fiber-only logical races (cooperative, one OS thread) are
not data races and are not reported; unexecuted paths are
not checked. See RACE.md for the full assessment.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def local_lib():
    base = Path.home() / "workspace" / "llvm-local" / "root"
    inc = base / "usr" / "include"
    lib = base / "usr" / "lib" / "x86_64-linux-gnu"
    args = []
    if inc.is_dir():
        args.append("-I" + str(inc))
    if lib.is_dir():
        args.append("-L" + str(lib))
    return args


def run_one(src, prog_args, timeout):
    report = {"program": str(src), "status": "unavailable",
              "races": [], "detail": ""}
    frontend = ROOT / "nxc-self"
    if not frontend.exists():
        report["detail"] = "nxc-self not built (make nxc-self)"
        return report
    if shutil.which("gcc") is None:
        report["detail"] = "gcc not on PATH (TSan link needs it)"
        return report
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        exe = tmp / "prog"
        r = subprocess.run(
            [str(frontend), "build", str(src), "-O2",
             "--race", "-o", str(exe)],
            capture_output=True, text=True, timeout=300,
            cwd=ROOT)
        if r.returncode != 0:
            report["status"] = "build-failed"
            report["detail"] = (r.stdout + r.stderr)[:500]
            return report
        # TSan shadow mapping can abort before main on some
        # kernels/ASLR layouts; retry under setarch -R. A real
        # race warning is never retried away.
        q = None
        for attempt in range(6):
            cmd = [str(exe), *prog_args]
            if attempt and shutil.which("setarch"):
                cmd = ["setarch", "x86_64", "-R", *cmd]
            try:
                q = subprocess.run(cmd, capture_output=True,
                                   text=True, timeout=timeout)
            except subprocess.TimeoutExpired:
                report["status"] = "timeout"
                report["detail"] = f"exceeded {timeout}s"
                return report
            if q.returncode == 0 or \
                    "WARNING: ThreadSanitizer" in q.stderr:
                break
        races = []
        for line in q.stderr.splitlines():
            if "WARNING: ThreadSanitizer" in line:
                races.append(line.strip())
        report["races"] = races
        report["stdout"] = q.stdout
        if races:
            report["status"] = "race"
            report["detail"] = q.stderr[:2000]
        elif q.returncode == 0:
            report["status"] = "clean"
        else:
            report["status"] = "program-failed"
            report["detail"] = (f"rc={q.returncode} "
                                + q.stderr[:500])
        return report


def main(argv):
    as_json = "--json" in argv
    argv = [a for a in argv if a != "--json"]
    timeout = 60
    if "--timeout" in argv:
        at = argv.index("--timeout")
        timeout = int(argv[at + 1])
        del argv[at:at + 2]
    if not argv:
        print(__doc__)
        return 2
    report = run_one(Path(argv[0]).resolve(), argv[1:],
                     timeout)
    if as_json:
        print(json.dumps(report, indent=2))
    else:
        print(f"race-report: {report['program']}: "
              f"{report['status']}")
        for race in report["races"]:
            print(f"  {race}")
        if report["detail"]:
            print(report["detail"])
    if report["status"] == "clean":
        return 0
    if report["status"] == "unavailable":
        return 2
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
