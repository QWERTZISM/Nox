#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""P2 runtime tranche: buffered/select/join direct handoff.

Buffered channel claim/park, select registration and join
registration run under the channel/join lock only and a
parking task direct-switches to the front ready task; a
finishing task direct-switches to its joiner. These checks
pin the semantics that must survive that: exact buffered
ping-pong/producer-consumer checksums at workers 1 and 2,
timeout/cancel/close/try codes, select wakeups with no
timeout rescue (buffered, rendezvous, sender-first),
join timeout/cancel/many-joiners and stale-joiner wake
validation, timer fairness during a direct chain,
deadlock detection, and named-task pprof output (cold
name/frames block). Standalone-runnable; not wired into
the Makefile.
"""
import os, shutil, subprocess, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = os.environ.get("NXC", str(ROOT / "nxc-self"))
checks = 0
failures = []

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
BUFFERED_PINGPONG = """
let runtime=AsyncRuntime();
let ab=AsyncChannel<long long>(1);
let ba=AsyncChannel<long long>(1);
let pong=runtime.spawn(closure once
    [copy ab:AsyncChannel<long long>,
     copy ba:AsyncChannel<long long>] ():void {
    let i:long long=0;
    while i<20000 {
        let v=ab.recv();
        let _rc=ba.send(v.unwrap()+1);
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
"""

def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))
        expect(tmp, "buffered pingpong w1 direct handoff",
               HEAD + BUFFERED_PINGPONG,
               "run 0 20000\nhandoffs>1000 true\n")
        expect(tmp, "buffered pingpong w2 direct handoff",
               HEAD + "let _w=async_set_workers(2);\n"
               + BUFFERED_PINGPONG,
               "run 0 20000\nhandoffs>1000 true\n")
        expect(tmp, "buffered many producers consumers w2",
               HEAD + """
let _w=async_set_workers(2);
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(16);
let p:long long=0;
while p<8 {
    let base=p*10000;
    let _t=runtime.spawn(closure once
        [copy ch:AsyncChannel<long long>,
         copy base:long long] ():void {
        let i:long long=0;
        while i<10000 {
            let _rc=ch.send(base+i);
            i=i+1;
        }
    });
    p=p+1;
}
let c:long long=0;
let consumers=Vector<long long>();
while c<4 {
    let consumer=runtime.spawn_result(closure once
        [copy ch:AsyncChannel<long long>] ():long long {
        let sum:long long=0;
        let i:long long=0;
        while i<20000 {
            let v=ch.recv();
            sum=sum+v.unwrap();
            i=i+1;
        }
        return sum;
    });
    consumers.push(consumer.task_id);
    c=c+1;
}
print("run",runtime.run());
let total:long long=0;
let i:long long=0;
while i<consumers.length() {
    let ct=AsyncTask(consumers.at(i));
    total=total+ct.result();
    i=i+1;
}
print("total",total);
""", "run 0\ntotal 3199960000\n")
        expect(tmp, "buffered timeout cancel close try",
               HEAD + """
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(1);
print("try send",ch.try_send(1));
print("try send full",ch.try_send(2));
let task=runtime.spawn(closure once
    [copy ch:AsyncChannel<long long>] ():void {
    print("send timeout",ch.send_timeout(7,30));
    let v=ch.recv();
    print("recv",v.unwrap());
    let w=ch.recv_timeout(30);
    print("recv timeout",w.is_err(),w.unwrap_err());
    let parked=ch.recv();
    print("parked recv",parked.unwrap_err());
});
let canceller=runtime.spawn(closure once
    [copy task:AsyncTask,copy ch:AsyncChannel<long long>]
    ():void {
    let _rc=async_sleep_ms(120);
    print("cancel",task.cancel());
    let _rc2=async_sleep_ms(30);
    print("close",ch.close());
});
print("run",runtime.run());
print("send closed",ch.send(1));
""", "try send 0\ntry send full 4\nsend timeout 2\nrecv 1\n"
     "recv timeout true 2\ncancel 0\nparked recv 1\n"
     "close 0\nrun 0\nsend closed 3\n")
        expect(tmp, "buffered close wakes parked sender",
               HEAD + """
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(1);
print("fill",ch.try_send(1));
let sender=runtime.spawn(closure once
    [copy ch:AsyncChannel<long long>] ():void {
    print("parked send",ch.send(2));
});
let closer=runtime.spawn(closure once
    [copy ch:AsyncChannel<long long>] ():void {
    let _rc=async_sleep_ms(30);
    print("close",ch.close());
});
print("run",runtime.run());
let v=ch.recv();
print("drain",v.unwrap());
let w=ch.recv();
print("empty closed",w.is_err(),w.unwrap_err());
""", "fill 0\nclose 0\nparked send 3\nrun 0\ndrain 1\n"
     "empty closed true 3\n")
        expect(tmp, "select buffered wake no timeout", HEAD + """
let runtime=AsyncRuntime();
let ab=AsyncChannel<long long>(1);
let ba=AsyncChannel<long long>(1);
let dummy=AsyncChannel<long long>(1);
let pong=runtime.spawn(closure once
    [copy ab:AsyncChannel<long long>,
     copy ba:AsyncChannel<long long>,
     copy dummy:AsyncChannel<long long>] ():void {
    let chans=Vector<AsyncChannel<long long>>();
    chans.push(ab); chans.push(dummy);
    let i:long long=0;
    while i<20000 {
        let got=async_select<long long>(chans.clone(),-1);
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
        expect(tmp, "select rendezvous and sender-first",
               HEAD + """
let runtime=AsyncRuntime();
let a=AsyncChannel<long long>(0);
let b=AsyncChannel<long long>(0);
let selector=runtime.spawn_result(closure once
    [copy a:AsyncChannel<long long>,
     copy b:AsyncChannel<long long>,
     copy runtime:AsyncRuntime] ():long long {
    let chans=Vector<AsyncChannel<long long>>();
    chans.push(a); chans.push(b);
    let sender=runtime.spawn(closure once
        [copy b:AsyncChannel<long long>] ():void {
        print("sender",b.send(55));
    });
    let got=async_select<long long>(chans.clone(),-1);
    print("select",got.index,got.status,got.value.unwrap());
    return got.value.unwrap();
});
print("run",runtime.run(),selector.result());
""", ("sender 0\nselect 1 0 55\nrun 0 55\n",
      "select 1 0 55\nsender 0\nrun 0 55\n"))
        expect(tmp, "select timeout cancel close", HEAD + """
let runtime=AsyncRuntime();
let a=AsyncChannel<long long>(1);
let b=AsyncChannel<long long>(1);
let task=runtime.spawn(closure once
    [copy a:AsyncChannel<long long>,
     copy b:AsyncChannel<long long>] ():void {
    let chans=Vector<AsyncChannel<long long>>();
    chans.push(a); chans.push(b);
    let first=async_select<long long>(chans.clone(),30);
    print("timeout",first.index,first.status);
    let second=async_select<long long>(chans.clone(),-1);
    print("cancelled",second.index,second.status);
});
let canceller=runtime.spawn(closure once
    [copy task:AsyncTask] ():void {
    let _rc=async_sleep_ms(90);
    print("cancel",task.cancel());
});
print("run",runtime.run());
print("close",a.close(),b.close());
let chans=Vector<AsyncChannel<long long>>();
chans.push(a); chans.push(b);
let got=async_select<long long>(chans.clone(),-1);
print("all closed",got.index,got.status);
""", "timeout -1 2\ncancel 0\ncancelled -1 1\nrun 0\n"
     "close 0 0\nall closed -1 3\n")
        expect(tmp, "join loop direct handoff", HEAD + """
let runtime=AsyncRuntime();
let main_task=runtime.spawn_result(closure once
    [copy runtime:AsyncRuntime] ():long long {
    let sum:long long=0;
    let i:long long=0;
    while i<20000 {
        let base=i;
        let child=runtime.spawn_result(closure once
            [copy base:long long] ():long long {
            return base+1;
        });
        let rc=child.join();
        sum=sum+child.result();
        i=i+1;
    }
    return sum;
});
print("run",runtime.run(),main_task.result());
print("handoffs>1000",async_direct_handoffs()>1000);
""", "run 0 200010000\nhandoffs>1000 true\n")
        expect(tmp, "join timeout stale joiner and many joiners",
               HEAD + """
let _w=async_set_workers(2);
let runtime=AsyncRuntime();
let target=runtime.spawn_result(closure once [] ():long long {
    let _rc=async_sleep_ms(150);
    return 42;
});
let main_task=runtime.spawn_result(closure once
    [copy target:AsyncTask,copy runtime:AsyncRuntime]
    ():long long {
    print("join timeout",target.join_timeout(30));
    let t0=async_now_ms();
    let _rc=async_sleep_ms(200);
    let slept=async_now_ms()-t0;
    print("slept>=150",slept>=150);
    print("join after",target.join(),target.result());
    let slow=runtime.spawn_result(closure once
        [] ():long long {
        let _rc=async_sleep_ms(50);
        return 7;
    });
    let j:long long=0;
    let joiners=Vector<long long>();
    while j<8 {
        let joiner=runtime.spawn_result(closure once
            [copy slow:AsyncTask] ():long long {
            let rc=slow.join();
            return slow.result();
        });
        joiners.push(joiner.task_id);
        j=j+1;
    }
    let total:long long=0;
    let i:long long=0;
    while i<joiners.length() {
        let jt=AsyncTask(joiners.at(i));
        let rc=jt.join();
        total=total+jt.result();
        i=i+1;
    }
    return total;
});
print("run",runtime.run(),main_task.result());
""", "join timeout 2\nslept>=150 true\njoin after 0 42\n"
     "run 0 56\n")
        expect(tmp, "join cancel", HEAD + """
let runtime=AsyncRuntime();
let target=runtime.spawn(closure once [] ():void {
    let _rc=async_sleep_ms(5000);
});
let joiner=runtime.spawn(closure once
    [copy target:AsyncTask] ():void {
    print("join",target.join());
});
let canceller=runtime.spawn(closure once
    [copy joiner:AsyncTask,copy target:AsyncTask] ():void {
    let _rc=async_sleep_ms(30);
    print("cancel joiner",joiner.cancel());
    let _rc2=async_sleep_ms(30);
    print("cancel target",target.cancel());
});
print("run",runtime.run());
""", "cancel joiner 0\njoin 1\ncancel target 0\nrun 0\n")
        expect(tmp, "timer fairness buffered direct chain",
               HEAD + """
let runtime=AsyncRuntime();
let ab=AsyncChannel<long long>(1);
let ba=AsyncChannel<long long>(1);
let tick=AsyncChannel<long long>(1);
let ticker=runtime.spawn(closure once
    [copy tick:AsyncChannel<long long>] ():void {
    let _rc=async_sleep_ms(30);
    let _s=tick.try_send(42);
});
let pong=runtime.spawn(closure once
    [copy ab:AsyncChannel<long long>,
     copy ba:AsyncChannel<long long>] ():void {
    let i:long long=0;
    while i<50000 {
        let v=ab.recv();
        let _rc=ba.send(v.unwrap()+1);
        i=i+1;
    }
});
let main_task=runtime.spawn_result(closure once
    [copy ab:AsyncChannel<long long>,
     copy ba:AsyncChannel<long long>,
     copy tick:AsyncChannel<long long>] ():long long {
    let tok:long long=0;
    let i:long long=0;
    while i<50000 {
        let _rc=ab.send(tok);
        let v=ba.recv();
        tok=v.unwrap();
        i=i+1;
    }
    let t=tick.recv_timeout(2000);
    print("tick",t.is_ok(),t.unwrap());
    return tok;
});
print("run",runtime.run(),main_task.result());
""", "tick true 42\nrun 0 50000\n")
        expect(tmp, "buffered select join deadlock detection",
               HEAD + """
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(1);
let a=runtime.spawn(closure once
    [copy ch:AsyncChannel<long long>] ():void {
    let v=ch.recv();
    print("a",v.is_err(),v.unwrap_err());
});
let b=runtime.spawn(closure once
    [copy ch:AsyncChannel<long long>] ():void {
    let chans=Vector<AsyncChannel<long long>>();
    chans.push(ch);
    let got=async_select<long long>(chans.clone(),-1);
    print("b",got.index,got.status);
});
print("deadlock run",runtime.run());
print("cancel",a.cancel(),b.cancel());
print("run2",runtime.run());
""", "deadlock run 1\ncancel 0 0\na true 1\nb -1 1\nrun2 0\n")
        expect(tmp, "named task pprof cold block",
               HEAD + 'import "std/profile.nx";\n' + """
let runtime=AsyncRuntime();
let named=runtime.spawn_named("p2-worker",closure once
    [] ():void {
    let _rc=async_sleep_ms(50);
});
let plain=runtime.spawn(closure once [] ():void {
    let _rc=async_sleep_ms(50);
});
let probe=runtime.spawn(closure once [] ():void {
    let _rc=async_sleep_ms(10);
    let dump=profile_fibers();
    print("has name",dump.contains("p2-worker"));
    print("has header",dump.contains("fibers:"));
});
print("run",runtime.run());
""", "has name true\nhas header true\nrun 0\n")
    print(f"p2_runtime: {checks - len(failures)}/{checks} passed")
    for f in failures:
        print("FAIL", f)
    return 1 if failures else 0

if __name__ == "__main__":
    raise SystemExit(main())
