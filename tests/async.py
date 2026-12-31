#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Async fibers (0.78): stackful cooperative tasks, typed
channels with backpressure and rendezvous, multi-way select,
structured scopes, cooperative cancellation with deterministic
cleanup, epoll fd await, deadlock detection, layout pins for
the closure fat record / storage descriptor ABI, and labelled
limits (panic kills the process, seed rejects the syntax).
Frontend-only: the C seed rejects closure/async syntax (S9).
"""
import os, shutil, signal, subprocess, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = os.environ.get("NXC", str(ROOT / "nxc-self"))
SEED = str(ROOT / "nixc")
checks = 0
failures = []

def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")

def build(tmp, src, compiler=FRONTEND, opt="-O2", extra=()):
    p = tmp / "t.nx"; p.write_text(src)
    exe = tmp / "tbin"
    if exe.exists(): exe.unlink()
    r = subprocess.run([compiler, "build", str(p), opt, *extra,
                        "-o", str(exe)],
                       capture_output=True, text=True, timeout=120,
                       cwd=ROOT)
    return r, exe

def expect(tmp, name, src, stdout, opt="-O2", extra=()):
    r, exe = build(tmp, src, opt=opt, extra=extra)
    if r.returncode != 0:
        check(name, False, f"build rejected: {(r.stdout + r.stderr)[:400]}")
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True,
                       timeout=30)
    check(name, q.returncode == 0 and q.stdout == stdout,
          f"rc={q.returncode} out={q.stdout!r} err={q.stderr!r} "
          f"want {stdout!r}")

def expect_audit(tmp, name, src, stdout):
    r, exe = build(tmp, src, extra=("--audit-heap",))
    if r.returncode != 0:
        check(name, False, f"build rejected: {(r.stdout + r.stderr)[:400]}")
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True,
                       timeout=30)
    check(name, q.returncode == 0 and q.stdout == stdout and
          "0 live blocks, 0 live bytes" in q.stderr,
          f"rc={q.returncode} out={q.stdout!r} err={q.stderr!r}")

def expect_reject(tmp, name, src, needle, compiler=FRONTEND):
    r, _ = build(tmp, src, compiler=compiler)
    check(name, r.returncode != 0 and needle in (r.stdout + r.stderr),
          f"rc={r.returncode} out={(r.stdout + r.stderr)[:400]!r}")

def expect_signal(tmp, name, src, sig):
    r, exe = build(tmp, src)
    if r.returncode != 0:
        check(name, False, f"build rejected: {(r.stdout + r.stderr)[:400]}")
        return
    q = subprocess.run([str(exe)], capture_output=True, text=True,
                       timeout=30)
    check(name, q.returncode == (sig if sig > 64 else -sig),
          f"rc={q.returncode} want signal {sig} out={q.stdout!r}")

HEAD = 'import "std/async.nx";\n'
TICKET = """
class Ticket { public let id:int; public constructor(i:int){self.id=i;}
    destructor(){print("drop ticket",self.id);} }
"""

def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))

        expect(tmp, "supported and layout pins", HEAD + """
print(async_supported());
print(sizeof(AsyncJob));
print(sizeof(AsyncJobResult));
print(sizeof(Option<long long>));
print(sizeof(String));
print(async_current_task());
print(async_yield());
""", "true\n32\n32\n24\n24\n-1\n-1\n")

        expect(tmp, "spawn yield order", HEAD + """
let runtime=AsyncRuntime();
let a=runtime.spawn(closure once ():void {
    print("a1"); let r=async_yield(); print("a2",r);
});
let b=runtime.spawn(closure once ():void {
    print("b1"); let r=async_yield(); print("b2",r);
});
print("run",runtime.run());
print(a.is_done(),b.is_done(),a.state());
""", "a1\nb1\na2 0\nb2 0\nrun 0\ntrue true 3\n")

        expect(tmp, "spawn result and join outside", HEAD + """
let runtime=AsyncRuntime();
let base:int=40;
let task=runtime.spawn_result(
    closure once [copy base:int] ():long long {
        let rc=async_sleep_ms(5);
        return (long long)base+2;
    });
print("join",task.join());
print("result",task.result());
print("join again",task.join());
print("cancel done",task.cancel(),task.state());
""", "join 0\nresult 42\njoin again 0\ncancel done 0 3\n")

        expect(tmp, "join from task and join timeout", HEAD + """
let runtime=AsyncRuntime();
let slow=runtime.spawn_result(closure once ():long long {
    let rc=async_sleep_ms(60);
    return 7;
});
let waiter=runtime.spawn(
    closure once [copy slow:AsyncTask] ():void {
        print("timeout",slow.join_timeout(10));
        print("join",slow.join(),slow.result());
    });
print("run",runtime.run());
""", "timeout 2\njoin 0 7\nrun 0\n")

        expect(tmp, "sleep ordering", HEAD + """
let runtime=AsyncRuntime();
let a=runtime.spawn(closure once ():void {
    let rc=async_sleep_ms(30); print("slow",rc);
});
let b=runtime.spawn(closure once ():void {
    let rc=async_sleep_ms(5); print("fast",rc);
});
print("run",runtime.run());
""", "fast 0\nslow 0\nrun 0\n")

        expect_audit(tmp, "capture across yield move ticket",
                     HEAD + TICKET + """
let runtime=AsyncRuntime();
let ticket=Ticket(9);
let task=runtime.spawn(
    closure once [move ticket:Ticket] ():void {
        let rc=async_yield();
        print("ticket",ticket.id);
        let rc2=async_sleep_ms(5);
        print("ticket again",ticket.id);
    });
print("run",runtime.run());
""", "ticket 9\nticket again 9\ndrop ticket 9\nrun 0\n")

        expect_reject(tmp, "borrow capture cannot escape to spawn",
                      HEAD + """
let runtime=AsyncRuntime();
let x:int=41;
let task=runtime.spawn(
    closure once [borrow x:int] ():void { print(x); });
print(runtime.run());
""", "cannot escape")

        expect_reject(tmp, "borrow_mut capture cannot escape",
                      HEAD + """
let runtime=AsyncRuntime();
let x:int=41;
let task=runtime.spawn(
    closure once [borrow_mut x:int] ():void { x=x+1; });
print(runtime.run());
""", "cannot escape")

        expect_audit(tmp, "cancel before start cleans captures",
                     HEAD + TICKET + """
let runtime=AsyncRuntime();
let ticket=Ticket(3);
let task=runtime.spawn(
    closure once [move ticket:Ticket] ():void {
        print("body must not run",ticket.id);
    });
print("cancel",task.cancel());
print("run",runtime.run());
print("state",task.state());
""", "cancel 0\ndrop ticket 3\nrun 0\nstate 4\n")

        expect_audit(tmp, "cancel parked sleep defer destructor",
                     HEAD + TICKET + """
let runtime=AsyncRuntime();
let victim=runtime.spawn(closure once ():void {
    let ticket=Ticket(5);
    defer print("defer ran");
    let rc=async_sleep_ms(10000);
    print("woke",rc,async_cancelled(),ticket.id);
});
let canceller=runtime.spawn(
    closure once [copy victim:AsyncTask] ():void {
        let rc=async_sleep_ms(10);
        print("cancel",victim.cancel());
    });
print("run",runtime.run());
print("state",victim.state());
""", "cancel 0\nwoke 1 true 5\ndefer ran\ndrop ticket 5\n"
     "run 0\nstate 4\n")

        expect(tmp, "bounded channel backpressure", HEAD + """
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(1);
let producer=runtime.spawn(
    closure once [copy ch:AsyncChannel<long long>] ():void {
        print("send1",ch.send(1));
        print("send2 start");
        print("send2",ch.send(2));
        print("send3",ch.send(3));
    });
let consumer=runtime.spawn(
    closure once [copy ch:AsyncChannel<long long>] ():void {
        let rc=async_sleep_ms(10);
        let a=ch.recv(); print("recv",a.unwrap());
        let b=ch.recv(); print("recv",b.unwrap());
        let c=ch.recv(); print("recv",c.unwrap());
    });
print("run",runtime.run());
print("len",ch.length(),"cap",ch.capacity());
""", "send1 0\nsend2 start\nrecv 1\nsend2 0\nrecv 2\n"
     "send3 0\nrecv 3\nrun 0\nlen 0 cap 1\n")

        expect(tmp, "try send full try recv empty", HEAD + """
let ch=AsyncChannel<long long>(1);
print(ch.try_send(10));
print(ch.try_send(20));
let a=ch.try_recv(); print(a.unwrap());
let b=ch.try_recv(); print(b.is_err(),b.unwrap_err());
print(ch.length());
""", "0\n4\n10\ntrue 4\n0\n")

        # Regression (0.80): two held recv results. The old
        # slice-descriptor zeroing via ptr_write was bypassed
        # at -O2, double-freeing the payload slot.
        expect(tmp, "two held recv results", HEAD + """
let ch=AsyncChannel<long long>(2);
print(ch.try_send(40));
print(ch.try_send(2));
let x=ch.try_recv();
let y=ch.try_recv();
print(x.is_ok(),y.is_ok(),x.unwrap()+y.unwrap());
""", "0\n0\ntrue true 42\n")

        expect(tmp, "rendezvous sender first", HEAD + """
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(0);
let p=runtime.spawn(
    closure once [copy ch:AsyncChannel<long long>] ():void {
        print("sending");
        print("sent",ch.send(7));
    });
let c=runtime.spawn(
    closure once [copy ch:AsyncChannel<long long>] ():void {
        let rc=async_sleep_ms(10);
        let v=ch.recv();
        print("recv",v.unwrap());
    });
print("run",runtime.run());
""", "sending\nrecv 7\nsent 0\nrun 0\n")

        expect(tmp, "rendezvous receiver first", HEAD + """
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(0);
let c=runtime.spawn(
    closure once [copy ch:AsyncChannel<long long>] ():void {
        let v=ch.recv();
        print("recv",v.unwrap());
    });
let p=runtime.spawn(
    closure once [copy ch:AsyncChannel<long long>] ():void {
        let rc=async_sleep_ms(10);
        print("sent",ch.send(8));
    });
print("run",runtime.run());
""", "sent 0\nrecv 8\nrun 0\n")

        expect(tmp, "channel close drain and wake", HEAD + """
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(2);
print(ch.try_send(1));
print(ch.try_send(2));
let consumer=runtime.spawn(
    closure once [copy ch:AsyncChannel<long long>] ():void {
        let a=ch.recv(); print("recv",a.unwrap());
        let b=ch.recv(); print("recv",b.unwrap());
        let c=ch.recv();
        print("closed",c.is_err(),c.unwrap_err());
    });
let closer=runtime.spawn(
    closure once [copy ch:AsyncChannel<long long>] ():void {
        print("close",ch.close());
        print("send after close",ch.send(3));
    });
print("run",runtime.run());
print("is_closed",ch.is_closed());
""", "0\n0\nrecv 1\nrecv 2\nclose 0\nsend after close 3\n"
     "closed true 3\nrun 0\nis_closed true\n")

        expect(tmp, "close wakes blocked sender", HEAD + """
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(1);
print(ch.try_send(1));
let producer=runtime.spawn(
    closure once [copy ch:AsyncChannel<long long>] ():void {
        print("blocked send",ch.send(2));
    });
let closer=runtime.spawn(
    closure once [copy ch:AsyncChannel<long long>] ():void {
        let rc=async_sleep_ms(10);
        print("close",ch.close());
    });
print("run",runtime.run());
""", "0\nclose 0\nblocked send 3\nrun 0\n")

        expect(tmp, "send recv timeouts", HEAD + """
let runtime=AsyncRuntime();
let full=AsyncChannel<long long>(1);
print(full.try_send(1));
let empty=AsyncChannel<long long>(1);
let task=runtime.spawn(
    closure once [copy full:AsyncChannel<long long>,
                  copy empty:AsyncChannel<long long>] ():void {
        print("send timeout",full.send_timeout(2,15));
        let v=empty.recv_timeout(15);
        print("recv timeout",v.is_err(),v.unwrap_err());
    });
print("run",runtime.run());
""", "0\nsend timeout 2\nrecv timeout true 2\nrun 0\n")

        expect_audit(tmp, "cancel blocked rendezvous send drops once",
                     HEAD + """
let runtime=AsyncRuntime();
let ch=AsyncChannel<String>(0);
let producer=runtime.spawn(
    closure once [copy ch:AsyncChannel<String>] ():void {
        let rc=ch.send(String.from("never delivered"));
        print("send rc",rc);
    });
let canceller=runtime.spawn(
    closure once [copy producer:AsyncTask] ():void {
        let rc=async_sleep_ms(10);
        print("cancel",producer.cancel());
    });
print("run",runtime.run());
""", "cancel 0\nsend rc 1\nrun 0\n")

        expect_audit(tmp, "string channel", HEAD + """
let runtime=AsyncRuntime();
let ch=AsyncChannel<String>(1);
let p=runtime.spawn(
    closure once [copy ch:AsyncChannel<String>] ():void {
        print("sent",ch.send(String.from("hello fiber")));
    });
let c=runtime.spawn(
    closure once [copy ch:AsyncChannel<String>] ():void {
        let v=ch.recv();
        let s=v.take();
        print("got",s.to_string());
    });
print("run",runtime.run());
""", "sent 0\ngot hello fiber\nrun 0\n")

        expect_audit(tmp, "job channel work queue", HEAD + TICKET + """
let runtime=AsyncRuntime();
let ch=AsyncChannel<AsyncJob>(2);
let ticket=Ticket(4);
print("queued",ch.try_send(
    closure once [move ticket:Ticket] ():void {
        print("job ticket",ticket.id);
    }));
let worker=runtime.spawn(
    closure once [copy ch:AsyncChannel<AsyncJob>] ():void {
        let got=ch.recv();
        let job=got.take();
        job();
    });
print("run",runtime.run());
""", "queued 0\njob ticket 4\ndrop ticket 4\nrun 0\n")

        expect(tmp, "select timeout and ready", HEAD + """
let runtime=AsyncRuntime();
let a=AsyncChannel<long long>(1);
let b=AsyncChannel<long long>(1);
let task=runtime.spawn(
    closure once [copy a:AsyncChannel<long long>,
                  copy b:AsyncChannel<long long>,
                  copy runtime:AsyncRuntime] ():void {
        let chans=Vector<AsyncChannel<long long>>();
        chans.push(a); chans.push(b);
        let first=async_select<long long>(chans.clone(),15);
        print("timeout",first.index,first.status);
        let sender=runtime.spawn(
            closure once [copy b:AsyncChannel<long long>] ():void {
                let rc=async_sleep_ms(10);
                let s=b.send(99);
            });
        let second=async_select<long long>(chans.clone(),1000);
        print("got",second.index,second.status,
              second.value.unwrap());
        let third=async_try_select<long long>(chans.clone());
        print("try",third.index,third.status);
    });
print("run",runtime.run());
""", "timeout -1 2\ngot 1 0 99\ntry -1 4\nrun 0\n")

        expect(tmp, "select all closed", HEAD + """
let a=AsyncChannel<long long>(1);
let b=AsyncChannel<long long>(1);
print(a.close(),b.close());
let chans=Vector<AsyncChannel<long long>>();
chans.push(a); chans.push(b);
let got=async_select<long long>(chans.clone(),1000);
print(got.index,got.status);
""", "0 0\n-1 3\n")

        expect(tmp, "select fairness rotation", HEAD + """
let a=AsyncChannel<long long>(4);
let b=AsyncChannel<long long>(4);
print(a.try_send(1),b.try_send(2));
print(a.try_send(3),b.try_send(4));
let chans=Vector<AsyncChannel<long long>>();
chans.push(a); chans.push(b);
let i:int=0;
while i<4 {
    let got=async_try_select<long long>(chans.clone());
    print(got.index,got.value.unwrap());
    i=i+1;
}
""", "0 0\n0 0\n0 1\n1 2\n0 3\n1 4\n")

        expect(tmp, "select rendezvous sender wakes", HEAD + """
let runtime=AsyncRuntime();
let a=AsyncChannel<long long>(0);
let b=AsyncChannel<long long>(0);
let task=runtime.spawn(
    closure once [copy a:AsyncChannel<long long>,
                  copy b:AsyncChannel<long long>,
                  copy runtime:AsyncRuntime] ():void {
        let chans=Vector<AsyncChannel<long long>>();
        chans.push(a); chans.push(b);
        let sender=runtime.spawn(
            closure once [copy b:AsyncChannel<long long>] ():void {
                let rc=async_sleep_ms(10);
                print("sender",b.send(55));
            });
        let got=async_select<long long>(chans.clone(),1000);
        print("got",got.index,got.status,got.value.unwrap());
    });
print("run",runtime.run());
""", "got 1 0 55\nsender 0\nrun 0\n")

        expect(tmp, "cancel parked select", HEAD + """
let runtime=AsyncRuntime();
let a=AsyncChannel<long long>(1);
let task=runtime.spawn(
    closure once [copy a:AsyncChannel<long long>] ():void {
        let chans=Vector<AsyncChannel<long long>>();
        chans.push(a);
        let got=async_select<long long>(chans.clone(),10000);
        print("select",got.index,got.status);
    });
let canceller=runtime.spawn(
    closure once [copy task:AsyncTask] ():void {
        let rc=async_sleep_ms(10);
        print("cancel",task.cancel());
    });
print("run",runtime.run());
""", "cancel 0\nselect -1 1\nrun 0\n")

        expect(tmp, "scope join all", HEAD + """
let runtime=AsyncRuntime();
let main=runtime.spawn(
    closure once [copy runtime:AsyncRuntime] ():void {
        let scope=AsyncScope(runtime);
        let a=scope.spawn(closure once ():void {
            let rc=async_sleep_ms(20); print("a done");
        });
        let b=scope.spawn_result(closure once ():long long {
            let rc=async_sleep_ms(5); return 42;
        });
        print("join",scope.join_all(1000));
        print("result",b.result(),"live",scope.live_count());
    });
print("run",runtime.run());
""", "a done\njoin 0\nresult 42 live 0\nrun 0\n")

        expect(tmp, "scope timeout cancels", HEAD + """
let runtime=AsyncRuntime();
let main=runtime.spawn(
    closure once [copy runtime:AsyncRuntime] ():void {
        let scope=AsyncScope(runtime);
        let a=scope.spawn(closure once ():void {
            let rc=async_sleep_ms(10000);
            print("a woke",rc);
        });
        print("join",scope.join_all(20));
        print("live",scope.live_count());
    });
print("run",runtime.run());
""", "a woke 1\njoin 2\nlive 0\nrun 0\n")

        expect(tmp, "scope destructor cancels and joins", HEAD + """
let runtime=AsyncRuntime();
let main=runtime.spawn(
    closure once [copy runtime:AsyncRuntime] ():void {
        if true {
            let scope=AsyncScope(runtime);
            let a=scope.spawn(closure once ():void {
                let rc=async_sleep_ms(10000);
                print("a woke",rc);
            });
            let rc=async_yield();
            print("leaving scope");
        }
        print("scope gone");
    });
print("run",runtime.run());
""", "leaving scope\na woke 1\nscope gone\nrun 0\n")

        expect(tmp, "fd await readable writable timeout", HEAD + """
let runtime=AsyncRuntime();
let pipe=async_pipe();
print(async_fd_set_nonblocking(pipe.read_fd,true));
let reader=runtime.spawn(
    closure once [copy pipe:AsyncPipe] ():void {
        print("await timeout",
              async_await_readable(pipe.read_fd,15));
        print("await",async_await_readable(pipe.read_fd,1000));
        print("byte",async_fd_read_byte(pipe.read_fd));
        print("writable",
              async_await_writable(pipe.write_fd,1000));
    });
let writer=runtime.spawn(
    closure once [copy pipe:AsyncPipe] ():void {
        let rc=async_sleep_ms(30);
        print("write",async_fd_write_byte(pipe.write_fd,65));
    });
print("run",runtime.run());
print(async_fd_close(pipe.read_fd));
print(async_fd_close(pipe.write_fd));
""", "0\nawait timeout 2\nwrite 0\nawait 0\nbyte 65\n"
     "writable 0\nrun 0\n0\n0\n")

        expect(tmp, "cancel parked fd await", HEAD + """
let runtime=AsyncRuntime();
let pipe=async_pipe();
let reader=runtime.spawn(
    closure once [copy pipe:AsyncPipe] ():void {
        print("await",async_await_readable(pipe.read_fd,10000));
    });
let canceller=runtime.spawn(
    closure once [copy reader:AsyncTask] ():void {
        let rc=async_sleep_ms(10);
        print("cancel",reader.cancel());
    });
print("run",runtime.run());
""", "cancel 0\nawait 1\nrun 0\n")

        expect(tmp, "deadlock detection", HEAD + """
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(1);
let task=runtime.spawn(
    closure once [copy ch:AsyncChannel<long long>] ():void {
        let v=ch.recv();
        print("recv status",v.is_err(),v.unwrap_err());
    });
print("join",task.join_timeout(50));
print("cancel",task.cancel());
print("run",runtime.run());
let ch2=AsyncChannel<long long>(1);
let stuck=runtime.spawn(
    closure once [copy ch2:AsyncChannel<long long>] ():void {
        let v=ch2.recv();
        print("recv2 status",v.is_err(),v.unwrap_err());
    });
print("deadlock run",runtime.run());
print("live",runtime.live_tasks());
print("cancel stuck",stuck.cancel());
print("run2",runtime.run());
""", "join 2\ncancel 0\nrecv status true 1\nrun 0\n"
     "deadlock run 1\nlive 1\ncancel stuck 0\n"
     "recv2 status true 1\nrun2 0\n")

        expect(tmp, "nested spawn and many tasks", HEAD + """
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(16);
let main=runtime.spawn(
    closure once [copy runtime:AsyncRuntime,
                  copy ch:AsyncChannel<long long>] ():void {
        let i:long long=0;
        while i<100 {
            let n=i;
            let task=runtime.spawn(
                closure once [copy n:long long,
                    copy ch:AsyncChannel<long long>] ():void {
                    let rc=ch.send(n);
                });
            i=i+1;
        }
        let total:long long=0;
        let got:long long=0;
        while got<100 {
            let v=ch.recv();
            total=total+v.unwrap();
            got=got+1;
        }
        print("total",total);
    });
print("run",runtime.run());
""", "total 4950\nrun 0\n")

        expect(tmp, "run from inside task rejected", HEAD + """
let runtime=AsyncRuntime();
let task=runtime.spawn(
    closure once [copy runtime:AsyncRuntime] ():void {
        print("inner run",runtime.run());
        print("current is task",async_current_task()>=0);
    });
print("run",runtime.run());
""", "inner run -35\ncurrent is task true\nrun 0\n")

        expect(tmp, "outside task channel and sleep", HEAD + """
let ch=AsyncChannel<long long>(2);
print(ch.send(40));
print(ch.send(2));
let a=ch.recv();
let b=ch.recv();
print(a.unwrap()+b.unwrap());
print(async_sleep_ms(5));
let chans=Vector<AsyncChannel<long long>>();
chans.push(ch);
let got=async_select<long long>(chans.clone(),10);
print("select outside",got.index,got.status);
""", "0\n0\n42\n0\nselect outside -1 2\n")

        expect(tmp, "channel destroy remaining", HEAD + """
let ch=AsyncChannel<long long>(4);
print(ch.try_send(1),ch.try_send(2));
print("remaining",ch.destroy());
print("send stale",ch.try_send(3));
let bad=AsyncChannel<long long>(-1);
print("invalid",bad.is_valid());
""", "0 0\nremaining 2\nsend stale -9\ninvalid false\n")

        expect(tmp, "async main convenience", HEAD + """
let base:int=40;
let result=async_main(
    closure once [copy base:int] ():long long {
        let rc=async_sleep_ms(5);
        return (long long)base+2;
    });
print(result,async_main_status());
""", "42 0\n")

        expect(tmp, "deep recursion on task stack", HEAD + """
closure Fact(x:long long):long long;
let runtime=AsyncRuntime();
let task=runtime.spawn_result(closure once ():long long {
    let fact:Fact=closure [rec fact:Fact] (v:long long):long long {
        if v<=1 { return 1; }
        let rc=async_yield();
        return v*fact(v-1);
    };
    return fact(10);
});
print("join",task.join(),"result",task.result());
""", "join 0 result 3628800\n")

        expect(tmp, "fairness alternating yields", HEAD + """
let runtime=AsyncRuntime();
let ch=AsyncChannel<long long>(64);
let a=runtime.spawn(
    closure once [copy ch:AsyncChannel<long long>] ():void {
        let i:long long=0;
        while i<5 {
            let s=ch.try_send(1);
            let rc=async_yield();
            i=i+1;
        }
    });
let b=runtime.spawn(
    closure once [copy ch:AsyncChannel<long long>] ():void {
        let i:long long=0;
        while i<5 {
            let s=ch.try_send(2);
            let rc=async_yield();
            i=i+1;
        }
    });
print("run",runtime.run());
let i:int=0;
while i<10 {
    let v=ch.try_recv();
    print(v.unwrap());
    i=i+1;
}
""", "run 0\n1\n2\n1\n2\n1\n2\n1\n2\n1\n2\n")

        expect_reject(tmp, "addr_of requires unsafe", """
let x:long long=41;
print(addr_of(x));
""", "addr_of requires unsafe")

        expect_reject(tmp, "addr_of reserved name", """
function addr_of(x:long long):long long { return x; }
print(addr_of(1));
""", "")

        expect(tmp, "addr_of place forms", """
struct Point { x:long long; y:long long; }
let p=Point(40,2);
let arr:long long[]=alloc(2);
arr[0]=42;
unsafe {
    print(addr_of(p.x)>0);
    print(addr_of(arr[0])>0);
    print(addr_of(arr)>0);
    print(addr_of(p)>0);
}
""", "true\ntrue\ntrue\ntrue\n")

        # Panic isolation is labelled, not faked: a panic in a
        # task kills the process (exit 101 via checked
        # arithmetic overflow, task context in the message).
        expect_signal(tmp, "panic in task kills process", HEAD + """
let runtime=AsyncRuntime();
let task=runtime.spawn(closure once ():void {
    let x:long long=9223372036854775807;
    print(x+1);
});
print("run",runtime.run());
""", 101)

        # Stack guard page: unbounded recursion on a small task
        # stack faults instead of corrupting neighbours.
        expect_signal(tmp, "stack guard fault", HEAD + """
function dive(n:long long):long long {
    if n>1000000 { return n; }
    return dive(n+1)+dive(n+1);
}
let runtime=AsyncRuntime();
let task=runtime.spawn_stack(closure once ():void {
    print(dive(0));
},16);
print("run",runtime.run());
""", signal.SIGSEGV)

        # Shipped example, compiler-checked and run.
        expect_audit(tmp, "examples/async.nx",
                     (ROOT / "examples" / "async.nx").read_text(),
                     "run 0\ntotal 100\nslow woke 1\n"
                     "scope join 2\nrun2 0\nawait 0\nbyte 65\n"
                     "run3 0\n")

        # Seed divergence: closures/async are frontend-only.
        expect_reject(tmp, "seed rejects async example", HEAD + """
let runtime=AsyncRuntime();
let task=runtime.spawn(closure once ():void { print(1); });
print(runtime.run());
""", "", compiler=SEED)

    for failure in failures:
        print("FAIL", failure)
    print(f"async: {checks - len(failures)}/{checks} PASS")
    if failures:
        raise SystemExit(1)

if __name__ == "__main__":
    main()
