#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""P1 runtime tranche: rendezvous direct handoff + base RSS.

Rendezvous (capacity-0) claim/park runs under the channel
lock only and a parking task direct-switches to its woken
partner. These checks pin the semantics that must survive
that: exact ping-pong/rendezvous checksums at workers 1
and 2, many-producer rendezvous, timeout/cancel/close/
try codes, select over rendezvous channels, timer
fairness during a direct chain, deadlock detection, and
the clean-page trim seam used for base RSS.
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
    q = subprocess.run([str(exe)], capture_output=True, text=True,
                       timeout=60)
    ok_out = q.stdout in stdout if isinstance(stdout, tuple) \
        else q.stdout == stdout
    check(name, q.returncode == 0 and ok_out,
          f"rc={q.returncode} out={q.stdout!r} err={q.stderr!r} "
          f"want {stdout!r}")

HEAD = 'import "std/async.nx";\n'
PINGPONG = """
let runtime=AsyncRuntime();
let ab=AsyncChannel<long long>(0);
let ba=AsyncChannel<long long>(0);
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
        expect(tmp, "rendezvous pingpong w1 direct handoff",
               HEAD + PINGPONG,
               "run 0 20000\nhandoffs>1000 true\n")
        expect(tmp, "rendezvous pingpong w2 direct handoff",
               HEAD + "let _w=async_set_workers(2);\n" + PINGPONG,
               "run 0 20000\nhandoffs>1000 true\n")
        expect(tmp, "rendezvous many producers w2", HEAD + """
let _w=async_set_workers(2);
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(0);
let p:long long=0;
while p<8 {
    let base=p*1000;
    let _t=runtime.spawn(closure once
        [copy ch:AsyncChannel<long long>,
         copy base:long long] ():void {
        let i:long long=0;
        while i<1000 {
            let _rc=ch.send(base+i);
            i=i+1;
        }
    });
    p=p+1;
}
let consumer=runtime.spawn_result(closure once
    [copy ch:AsyncChannel<long long>] ():long long {
    let sum:long long=0;
    let i:long long=0;
    while i<8000 {
        let v=ch.recv();
        sum=sum+v.unwrap();
        i=i+1;
    }
    return sum;
});
print("run",runtime.run(),consumer.result());
""", "run 0 31996000\n")
        expect(tmp, "rendezvous timeout cancel close try", HEAD + """
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(0);
print("try send",ch.try_send(1));
let empty=ch.try_recv();
print("try recv",empty.is_err(),empty.unwrap_err());
let task=runtime.spawn(closure once
    [copy ch:AsyncChannel<long long>] ():void {
    print("send timeout",ch.send_timeout(7,20));
    let v=ch.recv_timeout(20);
    print("recv timeout",v.is_err(),v.unwrap_err());
    print("parked send",ch.send(9));
});
let canceller=runtime.spawn(closure once
    [copy task:AsyncTask] ():void {
    let _rc=async_sleep_ms(80);
    print("cancel",task.cancel());
});
print("run",runtime.run());
let ch2=AsyncChannel<long long>(0);
let waiter=runtime.spawn(closure once
    [copy ch2:AsyncChannel<long long>] ():void {
    let v=ch2.recv();
    print("closed recv",v.is_err(),v.unwrap_err());
});
let closer=runtime.spawn(closure once
    [copy ch2:AsyncChannel<long long>] ():void {
    let _rc=async_sleep_ms(20);
    print("close",ch2.close());
});
print("run2",runtime.run());
print("send closed",ch2.send(1));
""", "try send 4\ntry recv true 4\nsend timeout 2\n"
     "recv timeout true 2\ncancel 0\nparked send 1\nrun 0\n"
     "close 0\nclosed recv true 3\nrun2 0\nsend closed 3\n")
        expect(tmp, "select rendezvous and timer fairness",
               HEAD + """
let runtime=AsyncRuntime();
let a=AsyncChannel<long long>(0);
let b=AsyncChannel<long long>(0);
let tick=AsyncChannel<long long>(1);
let ticker=runtime.spawn(closure once
    [copy tick:AsyncChannel<long long>] ():void {
    let _rc=async_sleep_ms(30);
    let _s=tick.try_send(42);
});
let selector=runtime.spawn(closure once
    [copy a:AsyncChannel<long long>,
     copy b:AsyncChannel<long long>,
     copy runtime:AsyncRuntime] ():void {
    let chans=Vector<AsyncChannel<long long>>();
    chans.push(a); chans.push(b);
    let sender=runtime.spawn(closure once
        [copy b:AsyncChannel<long long>] ():void {
        let _rc=async_sleep_ms(10);
        print("sender",b.send(55));
    });
    let got=async_select<long long>(chans.clone(),2000);
    print("select",got.index,got.status,got.value.unwrap());
});
let ab=AsyncChannel<long long>(0);
let ba=AsyncChannel<long long>(0);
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
""", ("select 1 0 55\nsender 0\ntick true 42\nrun 0 50000\n",
      "tick true 42\nselect 1 0 55\nsender 0\nrun 0 50000\n"))
        expect(tmp, "rendezvous deadlock detection", HEAD + """
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(0);
let a=runtime.spawn(closure once
    [copy ch:AsyncChannel<long long>] ():void {
    let v=ch.recv();
    print("a",v.is_err(),v.unwrap_err());
});
let b=runtime.spawn(closure once
    [copy ch:AsyncChannel<long long>] ():void {
    let v=ch.recv();
    print("b",v.is_err(),v.unwrap_err());
});
print("deadlock run",runtime.run());
print("cancel",a.cancel(),b.cancel());
print("run2",runtime.run());
""", "deadlock run 1\ncancel 0 0\na true 1\nb true 1\nrun2 0\n")
        expect(tmp, "buffered channel regression", HEAD + """
let _w=async_set_workers(2);
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(16);
let producer=runtime.spawn(closure once
    [copy ch:AsyncChannel<long long>] ():void {
    let i:long long=0;
    while i<10000 {
        let _rc=ch.send(i);
        i=i+1;
    }
    let _c=ch.close();
});
let consumer=runtime.spawn_result(closure once
    [copy ch:AsyncChannel<long long>] ():long long {
    let sum:long long=0;
    while true {
        let v=ch.recv();
        if v.is_err() {break;}
        sum=sum+v.unwrap();
    }
    return sum;
});
print("run",runtime.run(),consumer.result());
""", "run 0 49995000\n")
        expect(tmp, "clean page trim seam", """
import "std/string.nx";
extern function nx2_trim_clean_pages():long long;
let dropped:long long=0;
unsafe {dropped=nx2_trim_clean_pages();}
print("trim>=0",dropped>=0);
let s=String.from("still ");
s.append("alive");
print(s.to_string());
""", "trim>=0 true\nstill alive\n")
    print(f"p1_runtime: {checks - len(failures)}/{checks} passed")
    for f in failures:
        print("FAIL", f)
    return 1 if failures else 0

if __name__ == "__main__":
    raise SystemExit(main())
