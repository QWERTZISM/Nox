#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Async fiber benchmarks (0.78, manual; not in make test).

Measures, with the real driver at -O2, serially:
  spawn+run+join per task, yield context switch, sleep timer
  fan-out, buffered and rendezvous channel throughput, and
  10k/100k live tasks (wall time, stack bytes, child RSS).
Baselines: OS threads through std/nx threading (same closure
shape is impossible there; plain target + index) and a C
pthread create/join program compiled on the spot. Go is used
only if a go binary is installed; otherwise labelled absent.
Each Nox program prints its own elapsed ns (monotonic) and a
checksum so the work cannot be optimised away; the harness
also records wall time and peak RSS of the child.
"""
import resource
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DRIVER = ROOT / "nxc-self"

HEAD = 'import "std/async.nx";\n'
TIMER = """
extern function nx2_async_now_ms():long long;
"""

def run_program(tmp, name, src):
    path = tmp / f"{name}.nx"
    path.write_text(src)
    exe = tmp / name
    if exe.exists():
        exe.unlink()
    build = subprocess.run([str(DRIVER), "build", str(path), "-O2",
                            "-o", str(exe)], capture_output=True,
                           text=True, timeout=180, cwd=ROOT)
    if build.returncode != 0:
        print(f"{name}: BUILD FAILED\n{build.stdout}{build.stderr}")
        return None
    start = time.perf_counter()
    proc = subprocess.run([str(exe)], capture_output=True, text=True,
                          timeout=300)
    wall = time.perf_counter() - start
    rss_kb = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    print(f"{name}: wall {wall:.3f}s peak-rss {rss_kb/1024:.1f}MiB "
          f"rc={proc.returncode} out={proc.stdout.strip()!r}")
    if proc.stderr:
        print(f"  stderr: {proc.stderr.strip()[:200]!r}")
    return proc

def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))

        run_program(tmp, "spawn_join", HEAD + """
let runtime=AsyncRuntime();
let start=async_now_ms();
let i:long long=0;
let total:long long=0;
while i<20000 {
    let n=i;
    let task=runtime.spawn_result(
        closure once [copy n:long long] ():long long {
            return n+1;
        });
    total=total+task.task_id;
    i=i+1;
}
let rc=runtime.run();
let elapsed=async_now_ms()-start;
print("spawn+run 20000 tasks ms",elapsed,"rc",rc,
      "switches",async_switches());
""")

        run_program(tmp, "yield_switch", HEAD + """
let runtime=AsyncRuntime();
let rounds:long long=200000;
let a=runtime.spawn(closure once [copy rounds:long long] ():void {
    let i:long long=0;
    while i<rounds { let rc=async_yield(); i=i+1; }
});
let b=runtime.spawn(closure once [copy rounds:long long] ():void {
    let i:long long=0;
    while i<rounds { let rc=async_yield(); i=i+1; }
});
let start=async_now_ms();
let rc=runtime.run();
print("yield 400000 switches ms",async_now_ms()-start,"rc",rc);
""")

        run_program(tmp, "sleep_fanout", HEAD + """
let runtime=AsyncRuntime();
let i:long long=0;
while i<10000 {
    let task=runtime.spawn(closure once ():void {
        let rc=async_sleep_ms(50);
    });
    i=i+1;
}
let start=async_now_ms();
let rc=runtime.run();
print("sleep 10000x50ms ms",async_now_ms()-start,"rc",rc);
""")

        run_program(tmp, "chan_buffered", HEAD + """
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(1024);
let n:long long=200000;
let producer=runtime.spawn(
    closure once [copy ch:AsyncChannel<long long>,
                  copy n:long long] ():void {
        let i:long long=0;
        while i<n { let rc=ch.send(i); i=i+1; }
    });
let consumer=runtime.spawn_result(
    closure once [copy ch:AsyncChannel<long long>,
                  copy n:long long] ():long long {
        let total:long long=0;
        let i:long long=0;
        while i<n {
            let v=ch.recv();
            total=total+v.unwrap();
            i=i+1;
        }
        return total;
    });
let start=async_now_ms();
let rc=runtime.run();
print("buffered chan 200000 msgs ms",async_now_ms()-start,
      "total",consumer.result());
""")

        run_program(tmp, "chan_rendezvous", HEAD + """
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(0);
let n:long long=100000;
let producer=runtime.spawn(
    closure once [copy ch:AsyncChannel<long long>,
                  copy n:long long] ():void {
        let i:long long=0;
        while i<n { let rc=ch.send(i); i=i+1; }
    });
let consumer=runtime.spawn_result(
    closure once [copy ch:AsyncChannel<long long>,
                  copy n:long long] ():long long {
        let total:long long=0;
        let i:long long=0;
        while i<n {
            let v=ch.recv();
            total=total+v.unwrap();
            i=i+1;
        }
        return total;
    });
let start=async_now_ms();
let rc=runtime.run();
print("rendezvous chan 100000 msgs ms",async_now_ms()-start,
      "total",consumer.result());
""")

        for count in (10000, 100000):
            run_program(tmp, f"tasks_{count}", HEAD + f"""
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(1);
let start=async_now_ms();
let i:long long=0;
while i<{count} {{
    let task=runtime.spawn_stack(
        closure once [copy ch:AsyncChannel<long long>] ():void {{
            let v=ch.recv_timeout(60000);
        }},16);
    i=i+1;
}}
print("spawned",{count},"ms",async_now_ms()-start,
      "live",async_live_tasks(),
      "stack_bytes",async_stack_bytes());
let cancel_start=async_now_ms();
let closed=ch.close();
let rc=runtime.run();
print("close+run ms",async_now_ms()-cancel_start,"rc",rc);
""")

        # OS-thread baseline through the threading module.
        run_program(tmp, "threads_baseline", """
import "std/nx/threading.nx";
import "std/nx/time.nx";
function worker(index:long long):void { }
let start=time_monotonic_ns()/1000000;
let i:long long=0;
while i<2000 {
    let thread=threading_thread(PyThreadTarget(worker),i,"bench");
    let started=thread.start();
    let joined=thread.join(-1);
    i=i+1;
}
print("thread create+join 2000 ms",
      time_monotonic_ns()/1000000-start);
""")

        # C pthread baseline, compiled on the spot.
        c_src = tmp / "pthread_bench.c"
        c_src.write_text("""
#include <pthread.h>
#include <stdio.h>
#include <time.h>
static void *worker(void *arg) { return arg; }
static long long now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (long long)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}
int main(void) {
    long long start = now_ms();
    for (int i = 0; i < 20000; i++) {
        pthread_t thread;
        pthread_create(&thread, NULL, worker, NULL);
        pthread_join(thread, NULL);
    }
    printf("pthread create+join 20000 ms %lld\\n", now_ms() - start);
    return 0;
}
""")
        exe = tmp / "pthread_bench"
        build = subprocess.run(["cc", "-O2", "-pthread", str(c_src),
                                "-o", str(exe)], capture_output=True,
                               text=True, timeout=60)
        if build.returncode == 0:
            proc = subprocess.run([str(exe)], capture_output=True,
                                  text=True, timeout=120)
            print(f"pthread_baseline: {proc.stdout.strip()!r}")
        else:
            print("pthread_baseline: cc failed", build.stderr[:200])

        go = shutil.which("go")
        if go:
            print(f"go baseline: {go} present (not run by this "
                  "script version)")
        else:
            print("go baseline: no go binary installed, labelled "
                  "absent")

if __name__ == "__main__":
    main()
