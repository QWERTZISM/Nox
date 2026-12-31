#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""P4 runtime tranche: parked-stack copying + select set.

Stack copying: above 8192 live tasks a shallow parked
task (used stack <= 2048 bytes; channel-send parks
excluded) has its used stack copied to the heap and its
stack pages returned (MADV_DONTNEED), restored to the
same address on dispatch. These checks pin: copy-out
actually engages for recv/sleep/select/join parks at
workers 2 and 4 with exact local-state integrity after
copy-in, copied-now returns to 0, channel-send parks do
not copy, the opt-out disables it, cancellation of copied
tasks is exact, and the 4 KiB spawn_stack floor runs
shallow await jobs. Select: AsyncSelectSet reuses one set
with no Vector clone (ping-pong, fairness rotation,
rendezvous, cancel, String payload), closed+open parks
instead of busy-spinning, all-closed/empty codes, and a
TSan run over the select set when the toolchain has
it (many-task TSan is unavailable, see below). Standalone-runnable; wired into make test at P4 integration.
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

def expect(tmp, name, src, stdout):
    p = tmp / "t.nx"; p.write_text(src)
    exe = tmp / "tbin"
    if exe.exists(): exe.unlink()
    r = subprocess.run([FRONTEND, "build", str(p), "-O2",
                        "-o", str(exe)],
                       capture_output=True, text=True, timeout=180,
                       cwd=ROOT)
    if r.returncode != 0:
        check(name, False,
              f"build rejected: {(r.stdout + r.stderr)[:400]}")
        return
    try:
        q = subprocess.run([str(exe)], capture_output=True,
                           text=True, timeout=60)
    except subprocess.TimeoutExpired:
        check(name, False, "timed out after 60s")
        return
    ok_out = q.stdout in stdout if isinstance(stdout, tuple) \
        else q.stdout == stdout
    check(name, q.returncode == 0 and ok_out,
          f"rc={q.returncode} out={q.stdout!r} err={q.stderr!r} "
          f"want {stdout!r}")

HEAD = 'import "std/async.nx";\n'
SYNC = 'import "std/sync.nx";\n'

def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))

        expect(tmp, "select set pingpong no clone", HEAD + """
let runtime=AsyncRuntime();
let ab=AsyncChannel<long long>(1);
let ba=AsyncChannel<long long>(1);
let dummy=AsyncChannel<long long>(1);
let pong=runtime.spawn(closure once
    [copy ab:AsyncChannel<long long>,
     copy ba:AsyncChannel<long long>,
     copy dummy:AsyncChannel<long long>] ():void {
    let set=AsyncSelectSet<long long>();
    set.push(ab); set.push(dummy);
    let i:long long=0;
    while i<20000 {
        let got=set.select(-1);
        let _rc=ba.send(got.value.unwrap()+1);
        i=i+1;
    }
});
let main_task=runtime.spawn_result(closure once
    [copy ab:AsyncChannel<long long>,
     copy ba:AsyncChannel<long long>] ():long long {
    let tok:long long=0;
    let i:long long=0;
    while i<20000 {
        let _rc=ab.send(tok);
        let v=ba.recv();
        tok=v.unwrap();
        i=i+1;
    }
    return tok;
});
print("run",runtime.run(),main_task.result());
print("handoffs>1000",async_direct_handoffs()>1000);
""", "run 0 20000\nhandoffs>1000 true\n")

        expect(tmp, "select set fairness rotation", HEAD + """
let a=AsyncChannel<long long>(4);
let b=AsyncChannel<long long>(4);
print(a.try_send(1),b.try_send(2));
print(a.try_send(3),b.try_send(4));
let set=AsyncSelectSet<long long>();
set.push(a); set.push(b);
print("len",set.length());
let i:int=0;
while i<4 {
    let got=set.try_select();
    print(got.index,got.value.unwrap());
    i=i+1;
}
let empty=set.try_select();
print("empty",empty.index,empty.status);
""", "0 0\n0 0\nlen 2\n0 1\n1 2\n0 3\n1 4\nempty -1 4\n")

        expect(tmp, "select set closed plus open parks",
               HEAD + """
let runtime=AsyncRuntime();
let a=AsyncChannel<long long>(1);
let b=AsyncChannel<long long>(1);
let _c=a.close();
let selector=runtime.spawn_result(closure once
    [copy a:AsyncChannel<long long>,
     copy b:AsyncChannel<long long>] ():long long {
    let set=AsyncSelectSet<long long>();
    set.push(a); set.push(b);
    let t0=async_now_ms();
    let got=set.select(5000);
    print("closed+open",got.index,got.status,
          "waited>=40",async_now_ms()-t0>=40);
    let timed=set.select(40);
    print("closed+open timeout",timed.index,timed.status);
    if got.status==0 {return got.value.unwrap();}
    return -1;
});
let sender=runtime.spawn(closure once
    [copy b:AsyncChannel<long long>] ():void {
    let _rc=async_sleep_ms(60);
    let _s=b.send(99);
});
print("run",runtime.run(),selector.result());
""", "closed+open 1 0 waited>=40 true\n"
     "closed+open timeout -1 2\nrun 0 99\n")

        expect(tmp, "select set all closed and empty", HEAD + """
let a=AsyncChannel<long long>(1);
let b=AsyncChannel<long long>(1);
print(a.close(),b.close());
let set=AsyncSelectSet<long long>();
set.push(a); set.push(b);
let got=set.select(1000);
print("all closed",got.index,got.status);
let got2=set.try_select();
print("all closed try",got2.index,got2.status);
let empty=AsyncSelectSet<long long>();
let got3=empty.try_select();
print("empty try",got3.index,got3.status);
""", "0 0\nall closed -1 3\nall closed try -1 3\n"
     "empty try -1 4\n")

        expect(tmp, "select set rendezvous and cancel",
               HEAD + """
let runtime=AsyncRuntime();
let a=AsyncChannel<long long>(0);
let b=AsyncChannel<long long>(0);
let selector=runtime.spawn_result(closure once
    [copy a:AsyncChannel<long long>,
     copy b:AsyncChannel<long long>,
     copy runtime:AsyncRuntime] ():long long {
    let set=AsyncSelectSet<long long>();
    set.push(a); set.push(b);
    let sender=runtime.spawn(closure once
        [copy b:AsyncChannel<long long>] ():void {
        print("sender",b.send(55));
    });
    let got=set.select(-1);
    print("select",got.index,got.status,got.value.unwrap());
    let second=set.select(-1);
    print("cancelled",second.index,second.status);
    return got.value.unwrap();
});
let canceller=runtime.spawn(closure once
    [copy selector:AsyncTask] ():void {
    let _rc=async_sleep_ms(60);
    print("cancel",selector.cancel());
});
print("run",runtime.run(),selector.result());
""", ("sender 0\nselect 1 0 55\ncancel 0\n"
      "cancelled -1 1\nrun 0 55\n",
      "select 1 0 55\nsender 0\ncancel 0\n"
      "cancelled -1 1\nrun 0 55\n"))

        expect(tmp, "select set string payload slot reuse", HEAD + """
let runtime=AsyncRuntime();
let a=AsyncChannel<String>(1);
let b=AsyncChannel<String>(1);
let task=runtime.spawn_result(closure once
    [copy a:AsyncChannel<String>,
     copy b:AsyncChannel<String>] ():long long {
    let set=AsyncSelectSet<String>();
    set.push(a); set.push(b);
    let first=set.select(1000);
    let second=set.select(1000);
    print("got",first.index,second.index);
    let s1=first.value.take();
    let s2=second.value.take();
    print("text",s1.to_string(),s2.to_string());
    return s1.length()+s2.length();
});
let _s1=b.try_send(String.from("hello"));
let _s2=a.try_send(String.from("world!"));
print("run",runtime.run(),task.result());
""", "got 0 1\ntext world! hello\nrun 0 11\n")

        expect(tmp, "stack copy recv parked w2", HEAD + SYNC + """
let _w=async_set_workers(2);
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(0);
let counter=atomic_long_new(0);
let i:long long=0;
while i<20000 {
    let idx=i;
    let _t=runtime.spawn(closure once
        [copy ch:AsyncChannel<long long>,
         copy counter:AtomicLong,copy idx:long long] ():void {
        let marker=idx*3+1;
        let v=ch.recv();
        if v.is_err() && marker==idx*3+1 {
            let _old=counter.fetch_add(1);
        }
    });
    i=i+1;
}
let _rel=runtime.spawn(closure once
    [copy ch:AsyncChannel<long long>] ():void {
    let waited:long long=0;
    while async_stack_copied_tasks()<=19000 && waited<3000 {
        let _s=async_sleep_ms(50);
        waited=waited+50;
    }
    print("copied>19000",async_stack_copied_tasks()>19000);
    print("avg copy<=2048",
          async_stack_copy_bytes()<=
          async_stack_copied_tasks()*2048);
    let _c=ch.close();
});
print("run",runtime.run(),"count",counter.load());
print("copied now",async_stack_copied_tasks());
print("copyouts>19000",async_stack_copyouts()>19000);
""", "copied>19000 true\navg copy<=2048 true\n"
     "run 0 count 20000\ncopied now 0\ncopyouts>19000 true\n")

        expect(tmp, "stack copy sleep parked w4", HEAD + SYNC + """
let _w=async_set_workers(4);
let runtime=AsyncRuntime();
let counter=atomic_long_new(0);
let i:long long=0;
while i<12000 {
    let idx=i;
    let _t=runtime.spawn(closure once
        [copy counter:AtomicLong,copy idx:long long] ():void {
        let marker=idx+7;
        let _s=async_sleep_ms(1500);
        if marker==idx+7 {
            let _old=counter.fetch_add(1);
        }
    });
    i=i+1;
}
let _probe=runtime.spawn(closure once [] ():void {
    let waited:long long=0;
    while async_stack_copied_tasks()<=11000 && waited<1100 {
        let _s=async_sleep_ms(50);
        waited=waited+50;
    }
    print("copied>11000",async_stack_copied_tasks()>11000);
});
print("run",runtime.run(),"count",counter.load());
print("copied now",async_stack_copied_tasks());
""", "copied>11000 true\nrun 0 count 12000\ncopied now 0\n")

        expect(tmp, "stack copy select parked", HEAD + SYNC + """
let _w=async_set_workers(2);
let runtime=AsyncRuntime();
let a=AsyncChannel<long long>(1);
let b=AsyncChannel<long long>(1);
let counter=atomic_long_new(0);
let i:long long=0;
while i<10000 {
    let _t=runtime.spawn(closure once
        [copy a:AsyncChannel<long long>,
         copy b:AsyncChannel<long long>,
         copy counter:AtomicLong] ():void {
        let set=AsyncSelectSet<long long>();
        set.push(a); set.push(b);
        let got=set.select(-1);
        if got.status==3 {
            let _old=counter.fetch_add(1);
        }
    });
    i=i+1;
}
let _rel=runtime.spawn(closure once
    [copy a:AsyncChannel<long long>,
     copy b:AsyncChannel<long long>] ():void {
    let waited:long long=0;
    while async_stack_copied_tasks()<=9000 && waited<3000 {
        let _s=async_sleep_ms(50);
        waited=waited+50;
    }
    print("copied>9000",async_stack_copied_tasks()>9000);
    let _c1=a.close();
    let _c2=b.close();
});
print("run",runtime.run(),"count",counter.load());
print("copied now",async_stack_copied_tasks());
""", "copied>9000 true\nrun 0 count 10000\ncopied now 0\n")

        expect(tmp, "stack copy join parked", HEAD + SYNC + """
let _w=async_set_workers(2);
let runtime=AsyncRuntime();
let counter=atomic_long_new(0);
let target=runtime.spawn_result(closure once
    [] ():long long {
    let _s=async_sleep_ms(1500);
    return 42;
});
let i:long long=0;
while i<10000 {
    let _t=runtime.spawn(closure once
        [copy target:AsyncTask,
         copy counter:AtomicLong] ():void {
        let rc=target.join();
        if rc==0 && target.result()==42 {
            let _old=counter.fetch_add(1);
        }
    });
    i=i+1;
}
let _probe=runtime.spawn(closure once [] ():void {
    let waited:long long=0;
    while async_stack_copied_tasks()<=9000 && waited<3000 {
        let _s=async_sleep_ms(50);
        waited=waited+50;
    }
    print("copied>9000",async_stack_copied_tasks()>9000);
});
print("run",runtime.run(),"count",counter.load());
print("copied now",async_stack_copied_tasks());
""", "copied>9000 true\nrun 0 count 10000\ncopied now 0\n")

        expect(tmp, "stack copy send parked excluded",
               HEAD + SYNC + """
let _w=async_set_workers(2);
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(1);
let _fill=ch.try_send(1);
let counter=atomic_long_new(0);
let i:long long=0;
while i<20000 {
    let value=i;
    let _t=runtime.spawn(closure once
        [copy ch:AsyncChannel<long long>,
         copy counter:AtomicLong,
         copy value:long long] ():void {
        let rc=ch.send(value);
        if rc==3 {
            let _old=counter.fetch_add(1);
        }
    });
    i=i+1;
}
let _rel=runtime.spawn(closure once
    [copy ch:AsyncChannel<long long>] ():void {
    let _s=async_sleep_ms(800);
    print("copied<=2",async_stack_copied_tasks()<=2);
    let _c=ch.close();
});
print("run",runtime.run(),"count",counter.load());
""", "copied<=2 true\nrun 0 count 20000\n")

        expect(tmp, "stack copy opt out", HEAD + SYNC + """
print("set copy off",async_set_stack_copy(false));
let _w=async_set_workers(2);
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(0);
let counter=atomic_long_new(0);
let i:long long=0;
while i<20000 {
    let _t=runtime.spawn(closure once
        [copy ch:AsyncChannel<long long>,
         copy counter:AtomicLong] ():void {
        let _v=ch.recv();
        let _old=counter.fetch_add(1);
    });
    i=i+1;
}
let _rel=runtime.spawn(closure once
    [copy ch:AsyncChannel<long long>] ():void {
    let _s=async_sleep_ms(400);
    print("copyouts",async_stack_copyouts());
    let _c=ch.close();
});
print("run",runtime.run(),"count",counter.load());
""", "set copy off 0\ncopyouts 0\nrun 0 count 20000\n")

        expect(tmp, "stack copy cancel copied tasks",
               HEAD + SYNC + """
let _w=async_set_workers(2);
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(0);
let counter=atomic_long_new(0);
let ids=Vector<long long>();
let i:long long=0;
while i<20000 {
    let t=runtime.spawn(closure once
        [copy ch:AsyncChannel<long long>,
         copy counter:AtomicLong] ():void {
        let v=ch.recv();
        if v.is_err() && v.unwrap_err()==1 {
            let _old=counter.fetch_add(1);
        }
    });
    ids.push(t.task_id);
    i=i+1;
}
let _canceller=runtime.spawn(closure once
    [move ids:Vector<long long>] ():void {
    let waited:long long=0;
    while async_stack_copied_tasks()<=19000 && waited<3000 {
        let _s=async_sleep_ms(50);
        waited=waited+50;
    }
    print("copied>19000",async_stack_copied_tasks()>19000);
    let j:long long=0;
    while j<ids.length() {
        let t=AsyncTask(ids.at(j));
        let _rc=t.cancel();
        j=j+1;
    }
});
print("run",runtime.run(),"count",counter.load());
print("copied now",async_stack_copied_tasks());
""", "copied>19000 true\nrun 0 count 20000\ncopied now 0\n")

        expect(tmp, "small stack floor 4kib", HEAD + """
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(1);
let dummy=AsyncChannel<long long>(1);
let small=runtime.spawn_stack(closure once
    [copy ch:AsyncChannel<long long>,
     copy dummy:AsyncChannel<long long>] ():void {
    let _y=async_yield();
    let _s=async_sleep_ms(10);
    let set=AsyncSelectSet<long long>();
    set.push(ch); set.push(dummy);
    let got=set.select(1000);
    print("small select",got.index,got.status,
          got.value.unwrap());
},4);
let _send=ch.try_send(7);
print("run",runtime.run());
let clamped=runtime.spawn_stack(closure once [] ():void {
    let _s=async_sleep_ms(5);
    print("clamped ok");
},1);
print("run2",runtime.run());
""", "small select 0 0 7\nrun 0\nclamped ok\nrun2 0\n")

        # TSan over the select set at small scale. Many-task
        # TSan runs SEGV in the TSan runtime itself (shadow
        # mapping vs the stack arena) even with stack copy
        # disabled -- pre-existing, verified with
        # NX_ASYNC_STACK_COPY=0 -- so copied-stack TSan
        # coverage is labelled unavailable, not faked.
        tsan_src = tmp / "tsan_select.nx"
        tsan_src.write_text(HEAD + SYNC + """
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
""")
        q = subprocess.run(
            ["python3", str(ROOT / "tools" / "race_report.py"),
             "--timeout", "120", str(tsan_src)],
            capture_output=True, text=True, timeout=400,
            cwd=ROOT)
        if q.returncode == 2:
            skipped.append(
                f"tsan select set: {q.stdout.strip()[:160]}")
        else:
            check("tsan select set clean",
                  q.returncode == 0 and
                  "ThreadSanitizer" not in (q.stdout + q.stderr),
                  f"rc={q.returncode} out={q.stdout[:300]!r} "
                  f"err={q.stderr[:300]!r}")

    print(f"p4_runtime: {checks - len(failures)}/{checks} passed"
          f" ({len(skipped)} skipped)")
    for f in failures:
        print("FAIL", f)
    for s in skipped:
        print("SKIP", s)
    return 1 if failures else 0

if __name__ == "__main__":
    raise SystemExit(main())
