#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Item 28C regression: TSan select hang.

The p4/p5 TSan select programs intermittently hung past
their 120 s timeout (18/30 manual runs under setarch -R)
with both workers futex-blocked in TSan-internal mutexes
and no race reported. Root cause: stackful tasks migrate
between worker threads, but context switches did not
switch the TSan fiber, so instrumented shadow-stack frames
of unrelated tasks interleaved on one OS thread and
corrupted TSan state. Fix: per-task/per-scheduler TSan
fiber contexts switched at every context switch
(no_sync, so a mere switch creates no happens-before),
plus idle-wait snapshot-before-pick, steal-from-idle, and
deadline-publish generation rescan in the seam.

This suite builds both select programs once with --race
and loops each 25 times (exact totals, no TSan warning,
20 s per-run timeout), and verifies a deliberate data
race is still reported (fiber switching must not mask).
"""
import os, shutil, subprocess, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = os.environ.get("NXC", str(ROOT / "nxc-self"))
checks = 0
failures = []
skipped = []

def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")

P5 = """
import "std/async.nx"; import "std/sync.nx"; let _p=async_set_preemption(false,10);
let _w=async_set_workers(2); let runtime=AsyncRuntime(); let a=AsyncChannel<long long>(4);
let b=AsyncChannel<long long>(4); let i:long long=0; while i<2 { let base=i*1000;
    let _t=runtime.spawn(closure once
        [copy a:AsyncChannel<long long>, copy b:AsyncChannel<long long>, copy base:long long]():void {
        let set=AsyncSendSelectSet<long long>(); set.push(a); set.push(b); let j:long long=0;
        while j<500 { let sent=set.select_send(base+j,10000); j=j+1;
        }
    }); i=i+1;
} let receiver=runtime.spawn_result(closure once
    [copy a:AsyncChannel<long long>, copy b:AsyncChannel<long long>]():long long {
    let set=AsyncSelectSet<long long>(); set.push(a); set.push(b); let total:long long=0;
    let got:long long=0; while got<1000 { let picked=set.select(10000);
        total=total+picked.value.unwrap(); got=got+1;
    } return total;
}); print("run",runtime.run(),"total",receiver.result());
"""

P4 = """
import "std/async.nx"; import "std/sync.nx";
let _p=async_set_preemption(false,10);
let _w=async_set_workers(2);
let runtime=AsyncRuntime();
let a=AsyncChannel<long long>(4);
let b=AsyncChannel<long long>(4);
let counter=atomic_long_new(0);
let i:long long=0;
while i<4 {
    let base=i*1000;
    let _t=runtime.spawn(closure once
        [copy a:AsyncChannel<long long>,
         copy b:AsyncChannel<long long>,
         copy base:long long] ():void {
        let j:long long=0;
        while j<1000 {
            let _r1=a.send(base+j);
            let _r2=b.send(base+j);
            j=j+1;
        }
    });
    i=i+1;
}
let receiver=runtime.spawn_result(closure once
    [copy a:AsyncChannel<long long>,
     copy b:AsyncChannel<long long>,
     copy counter:AtomicLong] ():long long {
    let set=AsyncSelectSet<long long>();
    set.push(a); set.push(b);
    let total:long long=0;
    let got:long long=0;
    while got<8000 {
        let picked=set.select(10000);
        total=total+picked.value.unwrap();
        got=got+1;
    }
    return total;
});
print("run",runtime.run(),"total",receiver.result());
"""

RACE = """
import "std/async.nx";
static let counter:long long=0;
let _p=async_set_preemption(false,10);
let _w=async_set_workers(2);
let runtime=AsyncRuntime();
let i:long long=0;
while i<2 {
    let _t=runtime.spawn(closure once []():void {
        let j:long long=0;
        while j<200000 { counter=counter+1; j=j+1; }
    });
    i=i+1;
}
print("run",runtime.run(),"counter",counter);
"""

def build(tmp, name, src):
    p = tmp / f"{name}.nx"; p.write_text(src)
    exe = tmp / name
    env = dict(os.environ)
    local_lib = Path.home() / "workspace/llvm-local/root/usr/lib/x86_64-linux-gnu"
    if local_lib.is_dir():
        env["LIBRARY_PATH"] = str(local_lib) + ":" + env.get("LIBRARY_PATH", "")
        env["LD_LIBRARY_PATH"] = str(local_lib) + ":" + env.get("LD_LIBRARY_PATH", "")
    r = subprocess.run([FRONTEND, "build", str(p), "-O2", "--race",
                        "-o", str(exe)], capture_output=True,
                       text=True, timeout=300, cwd=ROOT, env=env)
    return r, exe, env

def run_loop(name, exe, env, want, runs=25):
    # setarch -R: TSan shadow mapping aborts before main on
    # some ASLR layouts; the hang reproduced under setarch.
    prefix = ["setarch", "x86_64", "-R"] if shutil.which("setarch") else []
    ok = 0
    for i in range(runs):
        try:
            q = subprocess.run(prefix + [str(exe)], capture_output=True,
                               text=True, timeout=20, env=env)
        except subprocess.TimeoutExpired:
            check(f"{name} run {i} no hang", False, "timeout 20s")
            return
        if q.returncode == 0 and q.stdout.strip() == want and \
                "ThreadSanitizer" not in q.stderr:
            ok += 1
        else:
            check(f"{name} run {i}", False,
                  f"rc={q.returncode} out={q.stdout[:120]!r} "
                  f"err={q.stderr[:200]!r}")
            return
    check(f"{name} {runs}/{runs} clean", ok == runs, f"ok={ok}")

def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))
        for name, src, want in (
                ("tsan_p5", P5, "run 0 total 749500"),
                ("tsan_p4", P4, "run 0 total 15996000")):
            r, exe, env = build(tmp, name, src)
            check(f"{name} build", r.returncode == 0,
                  (r.stdout + r.stderr)[:300])
            if r.returncode == 0:
                run_loop(name, exe, env, want)
        r, exe, env = build(tmp, "tsan_race", RACE)
        check("tsan_race build", r.returncode == 0,
              (r.stdout + r.stderr)[:300])
        if r.returncode == 0:
            prefix = ["setarch", "x86_64", "-R"] \
                if shutil.which("setarch") else []
            found = False
            for _ in range(5):
                try:
                    q = subprocess.run(prefix + [str(exe)],
                                       capture_output=True, text=True,
                                       timeout=30, env=env)
                except subprocess.TimeoutExpired:
                    break
                if "WARNING: ThreadSanitizer: data race" in q.stderr:
                    found = True
                    break
            check("deliberate race still reported", found,
                  "no TSan data-race warning in 5 runs")
    print(f"item28c_tsan_select: {checks - len(failures)}/{checks} passed"
          f" ({len(skipped)} skipped)")
    for f in failures:
        print("FAIL", f)
    for s in skipped:
        print("SKIP", s)
    return 1 if failures else 0

if __name__ == "__main__":
    raise SystemExit(main())
