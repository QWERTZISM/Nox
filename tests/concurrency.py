#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""M:N concurrency (0.115, sharded fast paths 0.119): parallel workers, work stealing,
SIGURG preemption of a never-yielding CPU hog, spawn from
tasks and OS threads, channel ping-pong across workers,
join/cancel/timeout/deadlock under the parallel scheduler,
Mutex owner identity across migration, 100k-task stress,
panic-in-task, Send/Sync adversarial rejects, TSan corpus.
Frontend-only; Linux seam (Windows/macOS -ENOSYS labelled).
"""
import os, shutil, subprocess, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = os.environ.get("NXC", str(ROOT / "nxc-self"))
checks = 0
skipped = []
failures = []

def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")

def build(tmp, src, extra=()):
    p = tmp / "t.nx"; p.write_text(src)
    exe = tmp / "tbin"
    if exe.exists(): exe.unlink()
    r = subprocess.run([FRONTEND, "build", str(p), "-O2",
                        *extra, "-o", str(exe)],
                       capture_output=True, text=True,
                       timeout=180, cwd=ROOT)
    return r, exe

def expect(tmp, name, src, stdout, env=None, timeout=60):
    r, exe = build(tmp, src)
    if r.returncode != 0:
        check(name, False,
              f"build rejected: {(r.stdout + r.stderr)[:400]}")
        return None
    full_env = dict(os.environ)
    if env: full_env.update(env)
    try:
        q = subprocess.run([str(exe)], capture_output=True,
                           text=True, timeout=timeout,
                           env=full_env)
    except subprocess.TimeoutExpired:
        check(name, False, f"timed out after {timeout}s")
        return None
    check(name, q.returncode == 0 and q.stdout == stdout,
          f"rc={q.returncode} out={q.stdout!r} "
          f"err={q.stderr[:300]!r} want {stdout!r}")
    return q

def expect_pred(tmp, name, src, pred, timeout=60):
    r, exe = build(tmp, src)
    if r.returncode != 0:
        check(name, False,
              f"build rejected: {(r.stdout + r.stderr)[:400]}")
        return None
    try:
        q = subprocess.run([str(exe)], capture_output=True,
                           text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        check(name, False, f"timed out after {timeout}s")
        return None
    check(name, q.returncode == 0 and pred(q.stdout),
          f"rc={q.returncode} out={q.stdout!r} "
          f"err={q.stderr[:300]!r}")
    return q

HEAD = 'import "std/async.nx";\nimport "std/sync.nx";\n'
HOG = """
function hog_work(n:long long):long long {
    let x:long long=88172645463325252;
    let i:long long=0;
    while i<n { x=x^(x<<13); x=x^(x>>7); x=x^(x<<17); i=i+1; }
    return x;
}
"""

def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))

        expect(tmp, "config validation and defaults", HEAD + """
print(async_workers());
print(async_set_workers(0),async_set_workers(65),
      async_set_workers(4),async_workers());
print(async_set_workers(1));
print(async_set_preemption(true,0),
      async_set_preemption(true,1001),
      async_set_preemption(false,10),
      async_preemption_enabled());
print(async_set_preemption(true,10),
      async_preemption_enabled());
print(async_steals()>=0,async_preemptions()>=0,
      async_ready_tasks(),async_global_queue_len());
""", "1\n-22 -22 0 4\n0\n-22 -22 0 false\n0 true\n"
     "true true 0 0\n")

        expect(tmp, "env workers", HEAD + """
print(async_workers());
""", "3\n", env={"NX_ASYNC_WORKERS": "3"})

        expect(tmp, "env preempt off", HEAD + """
print(async_preemption_enabled());
""", "false\n", env={"NX_ASYNC_PREEMPT": "0"})

        # Parallel correctness + distribution over workers.
        expect_pred(tmp, "parallel exact sum and distribution",
            HEAD + HOG + """
print(async_set_workers(4));
let runtime=AsyncRuntime();
let counter=atomic_long_new(0);
let i:long long=0;
while i<64 {
    let seed=i;
    let t=runtime.spawn(closure once
        [copy seed:long long, copy counter:AtomicLong] ():void {
        let x=hog_work(2000000+seed);
        if x==12345 { print("never"); }
        let old=counter.fetch_add(seed+1);
    });
    i=i+1;
}
print("run",runtime.run(),"sum",counter.load());
let used:long long=0;
let total:long long=0;
let w:long long=0;
while w<4 {
    let n=async_worker_tasks(w);
    total=total+n;
    if n>0 {used=used+1;}
    w=w+1;
}
print("workers-used",used,"tasks-run",total);
print(async_set_workers(1));
""", lambda out: "run 0 sum 2080" in out and
     int(out.split("workers-used ")[1].split()[0]) >= 2 and
     int(out.split("tasks-run ")[1].split()[0]) >= 64)

        # Work stealing: one spawner fills its local deque,
        # idle workers must steal (measured counters).
        expect_pred(tmp, "work stealing under imbalance",
            HEAD + HOG + """
print(async_set_workers(4));
let runtime=AsyncRuntime();
let counter=atomic_long_new(0);
let spawner=runtime.spawn(closure once
    [copy counter:AtomicLong] ():void {
    let runtime2=AsyncRuntime();
    let i:long long=0;
    while i<16 {
        let t=runtime2.spawn(closure once
            [copy counter:AtomicLong] ():void {
            let x=hog_work(20000000);
            if x==12345 { print("never"); }
            let old=counter.fetch_add(1);
        });
        i=i+1;
    }
});
print("run",runtime.run(),"done",counter.load());
print("steals",async_steals(),"stolen",async_stolen_tasks());
print(async_set_workers(1));
""", lambda out: "run 0 done 16" in out and
     int(out.split("steals ")[1].split()[0]) > 0 and
     int(out.split("stolen ")[1].split()[0]) > 0,
     timeout=120)

        # Preemption: hog never yields/awaits; ticker sleeps
        # and must still advance, finishing before the hog.
        expect_pred(tmp, "preemption hog vs ticker",
            HEAD + HOG + """
let runtime=AsyncRuntime();
let order=atomic_long_new(0);
let hog=runtime.spawn(closure once
    [copy order:AtomicLong] ():void {
    let x=hog_work(250000000);
    if x==12345 { print("never"); }
    let old=order.exchange(2);
});
let ticker=runtime.spawn(closure once
    [copy order:AtomicLong] ():void {
    let i:long long=0;
    while i<8 {
        let rc=async_sleep_ms(15);
        i=i+1;
    }
    let old=order.exchange(1);
});
let start=async_now_ms();
print("run",runtime.run(),"order",order.load(),
      "elapsed",async_now_ms()-start);
print("preemptions",async_preemptions());
""", lambda out: "run 0 order 2" in out and
     int(out.split("preemptions ")[1].split()[0]) > 0,
     timeout=120)

        # Contrast: preemption off, same shape starves the
        # ticker until the hog finishes (order flag proves
        # the mechanism, not cooperative luck).
        expect(tmp, "preemption off starves ticker",
            HEAD + HOG + """
print(async_set_preemption(false,10));
let runtime=AsyncRuntime();
let seq=atomic_long_new(0);
let hog=runtime.spawn(closure once
    [copy seq:AtomicLong] ():void {
    let x=hog_work(120000000);
    if x==12345 { print("never"); }
    let old=seq.exchange(1);
});
let ticker=runtime.spawn(closure once
    [copy seq:AtomicLong] ():void {
    let rc=async_sleep_ms(10);
    print("ticker sees",seq.load());
});
print("run",runtime.run());
print(async_set_preemption(true,10));
""", "0\nticker sees 1\nrun 0\n0\n", timeout=120)

        # Cancellation under preemption: hog ignores cancel
        # (join_timeout expires), ticker still completes,
        # stop flag lets the hog exit and join succeed.
        expect_pred(tmp, "cancel hog, ticker completes",
            HEAD + """
let runtime=AsyncRuntime();
let stop=atomic_long_new(0);
let ticks=atomic_long_new(0);
let hog=runtime.spawn(closure once
    [copy stop:AtomicLong] ():void {
    let x:long long=88172645463325252;
    while stop.load()==0 {
        let i:long long=0;
        while i<2000000 {
            x=x^(x<<13); x=x^(x>>7); x=x^(x<<17); i=i+1;
        }
    }
    if x==12345 { print("never"); }
});
let ticker=runtime.spawn(closure once
    [copy ticks:AtomicLong] ():void {
    let i:long long=0;
    while i<6 {
        let rc=async_sleep_ms(15);
        let old=ticks.fetch_add(1);
        i=i+1;
    }
});
print("ticker join",ticker.join_timeout(10000),
      "ticks",ticks.load());
print("cancel",hog.cancel());
print("hog join timeout",hog.join_timeout(200));
let old=stop.exchange(1);
print("hog join",hog.join_timeout(10000));
print("run",runtime.run());
""", lambda out: "ticker join 0 ticks 6" in out and
     "cancel 0" in out and "hog join timeout 2" in out and
     "hog join 0" in out and "run 0" in out, timeout=120)

        # Spawn from tasks: nested tree, exact count.
        expect(tmp, "spawn from tasks nested", HEAD + """
print(async_set_workers(4));
let runtime=AsyncRuntime();
let counter=atomic_long_new(0);
let root=runtime.spawn(closure once
    [copy counter:AtomicLong] ():void {
    let runtime2=AsyncRuntime();
    let i:long long=0;
    while i<4 {
        let child=runtime2.spawn(closure once
            [copy counter:AtomicLong] ():void {
            let runtime3=AsyncRuntime();
            let j:long long=0;
            while j<4 {
                let leaf=runtime3.spawn(closure once
                    [copy counter:AtomicLong] ():void {
                    let old=counter.fetch_add(1);
                });
                j=j+1;
            }
            let old=counter.fetch_add(10);
        });
        i=i+1;
    }
    let old=counter.fetch_add(100);
});
print("run",runtime.run(),"count",counter.load());
print(async_set_workers(1));
""", "0\nrun 0 count 156\n0\n")

        # Channel ping-pong across workers, both shapes.
        expect(tmp, "channel ping-pong parallel", HEAD + """
print(async_set_workers(4));
let runtime=AsyncRuntime();
let req=AsyncChannel<long long>(0);
let resp=AsyncChannel<long long>(0);
let server=runtime.spawn(closure once
    [copy req:AsyncChannel<long long>,
     copy resp:AsyncChannel<long long>] ():void {
    let i:long long=0;
    while i<20000 {
        let v=req.recv();
        let rc=resp.send(v.unwrap()+1);
        i=i+1;
    }
});
let client=runtime.spawn_result(closure once
    [copy req:AsyncChannel<long long>,
     copy resp:AsyncChannel<long long>] ():long long {
    let total:long long=0;
    let i:long long=0;
    while i<20000 {
        let rc=req.send(i);
        let v=resp.recv();
        total=total+v.unwrap();
        i=i+1;
    }
    return total;
});
print("run",runtime.run(),"total",client.result());
let buf=AsyncChannel<long long>(64);
let producer=runtime.spawn(closure once
    [copy buf:AsyncChannel<long long>] ():void {
    let i:long long=0;
    while i<50000 { let rc=buf.send(i); i=i+1; }
});
let consumer=runtime.spawn_result(closure once
    [copy buf:AsyncChannel<long long>] ():long long {
    let total:long long=0;
    let i:long long=0;
    while i<50000 {
        let v=buf.recv();
        total=total+v.unwrap();
        i=i+1;
    }
    return total;
});
print("run2",runtime.run(),"total2",consumer.result());
print(async_set_workers(1));
""", "0\nrun 0 total 200010000\n"
     "run2 0 total2 1249975000\n0\n", timeout=120)

        # 0.119 sharded queues/channel fast path: MPMC
        # buffered channel, spawn/yield churn, close-drain
        # and destroy-stale semantics under 4 workers.
        expect(tmp, "mpmc buffered + spawn churn 0.119",
            HEAD + """
print(async_set_workers(4));
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(128);
let total=atomic_long_new(0);
let p:long long=0;
while p<4 {
    let base=p*25000;
    let prod=runtime.spawn(closure once
        [copy base:long long,
         copy ch:AsyncChannel<long long>] ():void {
        let i:long long=0;
        while i<25000 {
            let rc=ch.send(base+i);
            i=i+1;
        }
    });
    p=p+1;
}
let c:long long=0;
while c<4 {
    let cons=runtime.spawn(closure once
        [copy ch:AsyncChannel<long long>,
         copy total:AtomicLong] ():void {
        let i:long long=0;
        while i<25000 {
            let v=ch.recv();
            let old=total.fetch_add(v.unwrap());
            i=i+1;
        }
    });
    c=c+1;
}
print("run",runtime.run(),"total",total.load(),
      "len",ch.length());
let counter=atomic_long_new(0);
let producer=runtime.spawn(closure once
    [copy counter:AtomicLong] ():void {
    let runtime2=AsyncRuntime();
    let i:long long=0;
    while i<20000 {
        let t=runtime2.spawn(closure once
            [copy counter:AtomicLong] ():void {
            let rc=async_yield();
            let old=counter.fetch_add(1);
        });
        i=i+1;
    }
});
print("run2",runtime.run(),"count",counter.load(),
      "live",async_live_tasks());
let small=AsyncChannel<long long>(4);
print("send",small.send(10),small.send(20),small.close(),
      small.send(30));
let a=small.recv();
let b=small.recv();
let d=small.recv();
print("drain",a.unwrap(),b.unwrap(),d.unwrap_err(),
      "destroy",small.destroy(),"len",small.length());
print(async_set_workers(1));
""", "0\nrun 0 total 4999950000 len 0\n"
     "run2 0 count 20000 live 0\n"
     "send 0 0 0 3\ndrain 10 20 3 destroy 0 len -9\n0\n",
     timeout=120)

        # Join/cancel/timeout/scope under parallel scheduler.
        expect(tmp, "join cancel timeout scope parallel",
            HEAD + """
print(async_set_workers(4));
let runtime=AsyncRuntime();
let sleeper=runtime.spawn(closure once ():void {
    let rc=async_sleep_ms(5000);
});
print("join timeout",sleeper.join_timeout(50));
print("cancel",sleeper.cancel());
print("join",sleeper.join_timeout(5000),
      "state",sleeper.state());
let quick=runtime.spawn_result(closure once ():long long {
    let rc=async_sleep_ms(20);
    return 42;
});
let slow=runtime.spawn(closure once ():void {
    let rc=async_sleep_ms(300);
});
print("join quick",quick.join(),"result",quick.result(),
      "slow done",slow.is_done());
print("run",runtime.run(),"slow done",slow.is_done());
let scope=AsyncScope(runtime);
let i:long long=0;
while i<8 {
    let t=scope.spawn(closure once ():void {
        let rc=async_sleep_ms(10);
    });
    i=i+1;
}
print("scope join",scope.join_all(5000),
      "live",scope.live_count());
print(async_set_workers(1));
""", "0\njoin timeout 2\ncancel 0\njoin 0 state 4\n"
     "join quick 0 result 42 slow done false\n"
     "run 0 slow done true\nscope join 0 live 0\n0\n")

        # set_workers while running is refused.
        expect(tmp, "set workers while running refused",
            HEAD + """
let runtime=AsyncRuntime();
let t=runtime.spawn_result(closure once ():long long {
    return (long long)async_set_workers(4);
});
print("run",runtime.run(),"rc",t.result(),
      "workers",async_workers());
""", "run 0 rc -16 workers 1\n")

        # Deadlock detection, parallel and single worker.
        expect(tmp, "deadlock detection parallel", HEAD + """
print(async_set_workers(4));
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(0);
let a=runtime.spawn(closure once
    [copy ch:AsyncChannel<long long>] ():void {
    let _v=ch.recv();
});
let b=runtime.spawn(closure once
    [copy ch:AsyncChannel<long long>] ():void {
    let _v=ch.recv();
});
print("run",runtime.run(),"live",async_live_tasks());
print("close",ch.close());
print("run2",runtime.run(),"live",async_live_tasks());
print(async_set_workers(1));
""", "0\nrun 1 live 2\nclose 0\nrun2 0 live 0\n0\n")

        # Mutex exact under parallel contention/migration.
        expect(tmp, "mutex exact parallel", HEAD + """
print(async_set_workers(4));
let runtime=AsyncRuntime();
let mutex=Mutex<long long>.new(0);
let i:long long=0;
while i<8 {
    let m=mutex.clone();
    let t=runtime.spawn(closure once
        [move m:Mutex<long long>] ():void {
        let j:long long=0;
        while j<5000 {
            let rc=m.lock();
            m.set(m.get()+1);
            let rc2=m.unlock();
            j=j+1;
        }
    });
    i=i+1;
}
print("run",runtime.run());
let rc=mutex.lock();
print("value",mutex.get());
let rc2=mutex.unlock();
print(async_set_workers(1));
""", "0\nrun 0\nvalue 40000\n0\n", timeout=180)

        # Select across workers.
        expect(tmp, "select parallel", HEAD + """
print(async_set_workers(4));
let runtime=AsyncRuntime();
let chans=Vector<AsyncChannel<long long>>();
let i:long long=0;
while i<3 {
    let ch=AsyncChannel<long long>(1);
    chans.push(ch.clone());
    let value=(i+1)*10;
    let t=runtime.spawn(closure once
        [copy ch:AsyncChannel<long long>,
         copy value:long long] ():void {
        let rc=async_sleep_ms(10+value);
        let rc2=ch.send(value);
    });
    i=i+1;
}
let receiver=runtime.spawn_result(closure once
    [move chans:Vector<AsyncChannel<long long>>]
    ():long long {
    let total:long long=0;
    let got:long long=0;
    while got<3 {
        let picked=async_select<long long>(
            chans.clone(),5000);
        if picked.status==0 {
            total=total+picked.value.unwrap();
            got=got+1;
        }
    }
    return total;
});
print("run",runtime.run(),"total",receiver.result());
print(async_set_workers(1));
""", "0\nrun 0 total 60\n0\n")

        # fd await across workers.
        expect(tmp, "fd await parallel", HEAD + """
print(async_set_workers(2));
let runtime=AsyncRuntime();
let pipe=async_pipe();
let read_fd=pipe.read_fd;
let write_fd=pipe.write_fd;
let writer=runtime.spawn(closure once
    [copy write_fd:int] ():void {
    let rc=async_sleep_ms(30);
    let rc2=async_fd_write_byte(write_fd,65);
});
let reader=runtime.spawn_result(closure once
    [copy read_fd:int] ():long long {
    let rc=async_await_readable(read_fd,5000);
    if rc!=0 {return -1;}
    return (long long)async_fd_read_byte(read_fd);
});
print("run",runtime.run(),"byte",reader.result());
print(async_set_workers(1));
""", "0\nrun 0 byte 65\n0\n")

        # 100k live tasks stress, exact wake count.
        expect_pred(tmp, "100k task stress", HEAD + """
print(async_set_workers(4));
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(1);
let counter=atomic_long_new(0);
let i:long long=0;
while i<100000 {
    let t=runtime.spawn_stack(closure once
        [copy ch:AsyncChannel<long long>,
         copy counter:AtomicLong] ():void {
        let _v=ch.recv_timeout(60000);
        let old=counter.fetch_add(1);
    },16);
    i=i+1;
}
print("live",async_live_tasks());
print("close",ch.close());
let start=async_now_ms();
print("run",runtime.run(),"count",counter.load(),
      "elapsed",async_now_ms()-start);
print(async_set_workers(1));
""", lambda out: "live 100000" in out and
     "run 0 count 100000" in out, timeout=300)

        # Panic in a named task kills the process, named.
        r, exe = build(tmp, HEAD + """
print(async_set_workers(2));
let runtime=AsyncRuntime();
let t=runtime.spawn_named("boom-task",closure once ():void {
    let rc=async_sleep_ms(10);
    panic("kaboom");
});
print("run",runtime.run());
""")
        if r.returncode != 0:
            check("panic in task", False,
                  f"build rejected: {(r.stdout + r.stderr)[:300]}")
        else:
            q = subprocess.run([str(exe)], capture_output=True,
                               text=True, timeout=30)
            check("panic in task",
                  q.returncode == 101 and
                  "boom-task" in q.stderr and
                  "kaboom" in q.stderr,
                  f"rc={q.returncode} err={q.stderr[:300]!r}")

        # Send/Sync adversarial: !Send capture rejected.
        r, _ = build(tmp, HEAD + """
let runtime=AsyncRuntime();
let rc=Rc<long long>.new(1);
let t=runtime.spawn(closure once
    [move rc:Rc<long long>] ():void {
    print(rc.get());
});
print(runtime.run());
""")
        check("rc capture into task rejected",
              r.returncode != 0,
              f"rc={r.returncode} out={(r.stdout + r.stderr)[:300]!r}")

        # Spawn from an OS thread while scheduler runs.
        expect(tmp, "spawn from OS thread", HEAD + """
import "std/nx/threading.nx";
static let ext_counter:long long=0;
function ext_worker(index:long long):void {
    let runtime=AsyncRuntime();
    let ch=AsyncChannel<long long>.from_id(index);
    let t=runtime.spawn(closure once
        [copy ch:AsyncChannel<long long>] ():void {
        let rc=ch.send(77);
    });
}
print(async_set_workers(2));
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(1);
let receiver=runtime.spawn_result(closure once
    [copy ch:AsyncChannel<long long>] ():long long {
    let v=ch.recv_timeout(10000);
    if v.is_err() {return -1;}
    return v.unwrap();
});
let thread=threading_thread(
    PyThreadTarget(ext_worker),ch.chan_id,"ext");
let _started=thread.start();
print("run",runtime.run(),"value",receiver.result());
let _joined=thread.join(-1);
print(async_set_workers(1));
""", "0\nrun 0 value 77\n0\n", timeout=60)

        # TSan corpus: parallel mutex/channel/atomics clean.
        tsan_src = tmp / "tsan.nx"
        tsan_src.write_text(HEAD + """
print(async_set_preemption(false,10));
print(async_set_workers(2));
let runtime=AsyncRuntime();
let counter=atomic_long_new(0);
let mutex=Mutex<long long>.new(0);
let ch=AsyncChannel<long long>(16);
let i:long long=0;
while i<4 {
    let m=mutex.clone();
    let t=runtime.spawn(closure once
        [copy counter:AtomicLong, move m:Mutex<long long>,
         copy ch:AsyncChannel<long long>] ():void {
        let j:long long=0;
        while j<2000 {
            let old=counter.fetch_add(1);
            let rc=m.lock();
            m.set(m.get()+1);
            let rc2=m.unlock();
            j=j+1;
        }
        let rc3=ch.send(1);
    });
    i=i+1;
}
let receiver=runtime.spawn_result(closure once
    [copy ch:AsyncChannel<long long>] ():long long {
    let total:long long=0;
    let j:long long=0;
    while j<4 {
        let v=ch.recv();
        total=total+v.unwrap();
        j=j+1;
    }
    return total;
});
print("run",runtime.run(),"counter",counter.load(),
      "recv",receiver.result());
let rc=mutex.lock();
print("mutex",mutex.get());
let rc2=mutex.unlock();
""")
        q = subprocess.run(
            ["python3", str(ROOT / "tools" / "race_report.py"),
             "--timeout", "120", str(tsan_src)],
            capture_output=True, text=True, timeout=400,
            cwd=ROOT)
        if q.returncode == 2:
            skipped.append(
                f"tsan parallel corpus: {q.stdout.strip()[:160]}")
        else:
            check("tsan parallel corpus clean",
                  q.returncode == 0 and
                  "ThreadSanitizer" not in (q.stdout + q.stderr),
                  f"rc={q.returncode} out={q.stdout[:300]!r} "
                  f"err={q.stderr[:300]!r}")

    for name in failures:
        print("FAIL", name)
    passed = checks - len(failures)
    if failures:
        print(f"concurrency: {passed}/{checks} PASS "
              f"({len(skipped)} skipped)")
        raise SystemExit(1)
    print(f"concurrency: {passed}/{checks} PASS "
          f"({len(skipped)} skipped)")
    for name in skipped:
        print("SKIP", name)

if __name__ == "__main__":
    main()
