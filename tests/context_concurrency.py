#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Context/concurrency (0.92): Go context propagation
(cancel/deadline/values/cause/without_cancel, ambient
per-fiber/per-thread), errgroup first-error cancel on fibers
and OS threads, sync WaitGroup/Once/Pool/SyncMap, web
handler request context, DB/HTTP client ctx forms, and the
TSan race corpus + tools/race_report.py (clean required,
deliberate race must be reported)."""
import os
import shutil
import socket
import subprocess
import tempfile
import threading
import time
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


def skip(name, why):
    skipped.append(f"{name}: {why}")


def build(tmp, src, extra=()):
    p = tmp / "t.nx"
    p.write_text(src)
    exe = tmp / "tbin"
    if exe.exists():
        exe.unlink()
    r = subprocess.run(
        [FRONTEND, "build", str(p), "-O2", *extra,
         "-o", str(exe)],
        capture_output=True, text=True, timeout=180, cwd=ROOT)
    return r, exe


def expect(tmp, name, src, stdout, extra=()):
    r, exe = build(tmp, src, extra)
    if r.returncode != 0:
        check(name, False,
              f"build rejected: {(r.stdout + r.stderr)[:400]}")
        return
    q = subprocess.run([str(exe)], capture_output=True,
                       text=True, timeout=60)
    check(name, q.returncode == 0 and q.stdout == stdout,
          f"rc={q.returncode} out={q.stdout!r} "
          f"err={q.stderr[:300]!r} want {stdout!r}")


def expect_audit(tmp, name, src, stdout):
    r, exe = build(tmp, src, ("--audit-heap",))
    if r.returncode != 0:
        check(name, False,
              f"build rejected: {(r.stdout + r.stderr)[:400]}")
        return
    q = subprocess.run([str(exe)], capture_output=True,
                       text=True, timeout=60)
    check(name, q.returncode == 0 and q.stdout == stdout
          and "0 live blocks, 0 live bytes" in q.stderr,
          f"rc={q.returncode} out={q.stdout!r} "
          f"err={q.stderr[:300]!r}")


CTX = 'import "std/context.nx";\n'

CONTEXT_SRC = CTX + r'''
let pair=context_with_cancel(context_background());
let child=context_with_value(pair.ctx.clone(),"request_id","r-42");
let child2=context_with_value_long(child.clone(),"attempt",3);
let timed=context_with_timeout(child2.clone(),10000);
let who=child2.value_or("request_id","none");
print(who.to_string());
let attempt=child2.value_long("attempt");
print(attempt.unwrap());
let missing=child2.value("missing");
print(missing.is_none());
print(timed.ctx.remaining_ms()>0,timed.ctx.deadline_ms()>0);
print(pair.cancel.cancel_cause("client gone"));
print(pair.cancel.cancel());
print(child.is_done(),child.err());
let cause=child.cause();
print(cause.to_string());
print(timed.ctx.wait(1000));
let detached=context_without_cancel(child.clone());
print(detached.is_done());
let kept=detached.value_or("request_id","x");
print(kept.to_string());
let short=context_with_timeout(context_background(),20);
print(short.ctx.is_done());
print(short.ctx.wait(2000),short.ctx.err());
let cause2=short.ctx.cause();
print(cause2.to_string());
let past=context_with_deadline(context_background(),
                               context_now_ms()-1);
print(past.ctx.err(),past.ctx.remaining_ms());
let checked=child.check();
print(checked.unwrap_err());
context_clear_current();
'''
CONTEXT_OUT = ("r-42\n3\ntrue\ntrue true\ntrue\nfalse\n"
               "true 1\nclient gone\ntrue\nfalse\nr-42\n"
               "false\ntrue 2\ndeadline exceeded\n2 0\n1\n")

SYNC_SRC = r'''
import "std/sync_go.nx";
static let runs:long long=0;
let group=WaitGroup.new();
group.add(2);
group.done();
print(group.wait(10),group.count());
group.done();
print(group.wait(1000),group.count());
let once=Once.new();
print(once.do(closure once ():void { runs=runs+1; }));
print(once.do(closure once ():void { runs=runs+10; }));
print(runs,once.done());
let pool=Pool<long long>.new(2);
let empty=pool.get();
print(empty.is_none(),pool.misses());
print(pool.put(7),pool.put(8),pool.put(9),pool.drops());
let got=pool.get();
print(got.unwrap(),pool.hits(),pool.length());
print(pool.drain(),pool.length());
let map=SyncMap<string,long long>.new();
map.store("a",1);
map.store("b",2);
let prev=map.load_or_store("a",99);
print(prev.unwrap(),map.length());
let fresh=map.load_or_store("c",3);
print(fresh.unwrap(),map.length());
print(map.compare_and_swap("a",1,10));
print(map.compare_and_swap("a",1,11));
let swapped=map.swap("b",20);
print(swapped.unwrap());
print(map.compare_and_delete("b",20),map.length());
let keys=map.keys();
print(keys.length());
let removed=map.load_and_delete("a");
print(removed.unwrap(),map.length());
map.clear();
print(map.length());
'''
SYNC_OUT = ("false 1\ntrue 0\ntrue\nfalse\n1 true\n"
            "true 1\ntrue true false 1\n8 1 1\n1 0\n"
            "1 2\n3 3\ntrue\nfalse\n2\ntrue 2\n2\n10 1\n0\n")

FIBER_SRC = r'''
import "std/context_async.nx";
import "std/errgroup.nx";
let runtime=AsyncRuntime();
let pair=context_with_cancel(
    context_with_value(context_background(),"who","fiber-a"));
let channel=AsyncChannel<long long>(1);
let done=context_done_channel(runtime,pair.ctx.clone());
let a=spawn_ctx(runtime,pair.ctx.clone(),closure once ():void {
    let cur=context_current();
    let who=cur.value_or("who","none");
    print("a",who.to_string());
    let rc=async_sleep_ctx(cur.clone(),1000);
    print("a sleep rc",rc);
});
let b=spawn_ctx(runtime,
    context_with_value(context_background(),"who","fiber-b"),
    closure once ():void {
        let rc=async_sleep_ms(10);
        let cur=context_current();
        let who=cur.value_or("who","none");
        print("b",who.to_string(),cur.is_done());
    });
let cancel=pair.cancel.clone();
let canceller=runtime.spawn(
    closure once [move cancel:CancelFunc]():void {
        let rc=async_sleep_ms(20);
        let won=cancel.cancel();
        print("cancelled",won);
    });
print("send",chan_send_ctx<long long>(
    pair.ctx.clone(),channel.clone(),5));
let got=chan_recv_ctx<long long>(pair.ctx.clone(),
                                 channel.clone());
print("recv",got.unwrap());
print("run",runtime.run());
print("done closed",done.is_closed());
let late=chan_recv_ctx<long long>(pair.ctx.clone(),
                                  channel.clone());
print("late recv err",late.unwrap_err());
let channels=Vector<AsyncChannel<long long>>();
channels.push(channel.clone());
let selected=select_ctx<long long>(pair.ctx.clone(),
                                   move channels);
print("select status",selected.status);
print("destroy",channel.destroy(),done.destroy());
// errgroup on fibers: first error cancels siblings
let group=ErrGroup.new(runtime);
group.go_ctx(closure once (ctx:Context):long long {
    let rc=async_sleep_ms(30);
    print("slow sees cancel",ctx.is_done());
    return 0;
});
group.go(closure once ():long long {
    let rc=async_sleep_ms(5);
    return 7;
});
group.go(closure once ():long long {
    let rc=async_sleep_ms(60);
    let cur=context_current();
    print("sibling sees cancel",cur.is_done());
    return cur.err();
});
print("errgroup wait",group.wait());
let group_ctx=group.context();
let cause=group_ctx.cause();
print(cause.to_string());
// limit: try_go refuses beyond the bound
let limited=ErrGroup.new(runtime);
limited.set_limit(1);
print(limited.try_go(closure once ():long long {
    let rc=async_sleep_ms(10);
    return 0;
}));
print(limited.try_go(closure once ():long long {
    return 3;
}));
print("limited wait",limited.wait());
context_clear_current();
'''
FIBER_OUT = ("send 0\nrecv 5\na fiber-a\nb fiber-b false\n"
             "cancelled true\na sleep rc 1\nrun 0\n"
             "done closed true\nlate recv err 1\n"
             "select status 1\ndestroy 0 0\n"
             "slow sees cancel true\n"
             "sibling sees cancel true\nerrgroup wait 7\n"
             "errgroup: task failed with code 7\n"
             "true\nfalse\nlimited wait 0\n")

THREAD_SRC = r'''
import "std/errgroup.nx";
import "std/sync_go.nx";
static let once_runs:long long=0;
let group=WaitGroup.new();
let map=SyncMap<long long,long long>.new();
let pool=Pool<long long>.new(4);
let once=Once.new();
let tgroup=ThreadErrGroup.new();
tgroup.set_limit(4);
for i in range(0,8) {
    group.add(1);
    let index=i;
    let g=group.clone();
    let m=map.clone();
    let p=pool.clone();
    let o=once.clone();
    tgroup.go(closure once [copy index:long long,
            move g:WaitGroup,
            move m:SyncMap<long long,long long>,
            move p:Pool<long long>,
            move o:Once]():long long {
        m.store(index,index*10);
        let pooled=p.put(index);
        let ran=o.do(closure once ():void {
            once_runs=once_runs+1;
        });
        g.done();
        return 0;
    });
}
print("errgroup",tgroup.wait());
print("waitgroup",group.wait(5000));
print("map",map.length());
let v=map.load(3);
print(v.unwrap());
print("once",once_runs);
print("pool length",pool.length()<=4);
let failing=ThreadErrGroup.new();
failing.go_ctx(closure once (ctx:Context):long long {
    let _slept=time_sleep(0.05);
    print("thread sibling cancelled",ctx.is_done());
    return 0;
});
failing.go(closure once ():long long { return 9; });
print("failing wait",failing.wait());
context_clear_current();
'''
THREAD_OUT = ("errgroup 0\nwaitgroup true\nmap 8\n30\n"
              "once 1\npool length true\n"
              "thread sibling cancelled true\n"
              "failing wait 9\n")

WEB_SRC = r'''
import "std:web/web";
class App extends WebApp {
    public constructor() {
        super();
    }
    public override function handle_middleware_before(
            ctx:WebContext,middleware_id:long long
            ):WebContext {
        ctx.set_ctx_value("request_id","req-1");
        return move ctx;
    }
    public override function handle_route(
            ctx:WebContext):WebContext {
        let cur=context_current();
        let request_ctx=ctx.ctx();
        let from_ctx=request_ctx.value_or("request_id","none");
        let from_current=cur.value_or("request_id","none");
        let out=String.from(from_ctx.to_string());
        out.append("/");
        out.append(from_current.to_string());
        out.append("/");
        if request_ctx.remaining_ms()>0 {
            out.append("deadline");
        }
        ctx.text(200,out.to_string());
        return move ctx;
    }
}
function make_app():App {
    let app=App();
    app.request_timeout_ms=5000;
    app.use(1);
    app.get("/ctx",1);
    return move app;
}
let server=WebServer<App>(make_app(),WebServerConfig());
let ctx=WebContext(String.from("GET"),String.from("/ctx"),
                   String(),PyHeaders(),String(),
                   String.from("127.0.0.1"));
let done=server.dispatch(move ctx);
print(done.status);
print(done.response_body.to_string());
let final_ctx=done.ctx();
print(final_ctx.is_done());
context_clear_current();
'''
WEB_OUT = "200\nreq-1/req-1/deadline\ntrue\n"


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def client_src(http_port, redis_port):
    return r'''
import "std/nx/http_client.nx";
import "std:web/web";
let cancelled=context_with_cancel(context_background());
let won=cancelled.cancel.cancel();
let conn=PyHTTPConnection.http("127.0.0.1",%d,5000);
let refused=conn.request_ctx(cancelled.ctx.clone(),"GET","/",
                             String(),PyHeaders());
print("http cancelled",refused.unwrap_err());
let slow=context_with_timeout(context_background(),50);
let conn2=PyHTTPConnection.http("127.0.0.1",%d,5000);
let timed=conn2.request_ctx(slow.ctx.clone(),"GET","/",
                            String(),PyHeaders());
print("http deadline",timed.unwrap_err());
let live=context_with_timeout(context_background(),5000);
let conn3=PyHTTPConnection.http("127.0.0.1",%d,5000);
let ok=conn3.request_ctx(live.ctx.clone(),"GET","/",
                         String(),PyHeaders());
print("http ok",ok.is_ok());
if ok.is_ok() {
    let response=ok.take();
    print(response.status);
}
let redis_r=redis_connect("127.0.0.1",%d,5000);
print("redis connect",redis_r.is_ok());
let redis=redis_r.take();
let args=Vector<string>();
args.push("PING");
let pong=redis.command_ctx(live.ctx.clone(),move args);
print("redis ping",pong.is_ok());
let args2=Vector<string>();
args2.push("PING");
let refused2=redis.command_ctx(cancelled.ctx.clone(),
                               move args2);
print("redis cancelled",refused2.unwrap_err());
redis.close();
context_clear_current();
''' % (http_port, http_port, http_port, redis_port)


def serve_http(port, hits):
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", port))
    srv.listen(8)
    srv.settimeout(180)
    try:
        while True:
            conn, _ = srv.accept()
            hits.append(1)
            data = conn.recv(4096)
            if len(hits) == 1:
                time.sleep(0.4)  # slow: deadline must fire
            body = b"ok"
            conn.sendall(b"HTTP/1.1 200 OK\r\n"
                         b"Content-Length: 2\r\n"
                         b"Connection: close\r\n\r\n" + body)
            conn.close()
    except (socket.timeout, OSError):
        pass
    finally:
        srv.close()


def serve_redis(port):
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", port))
    srv.listen(8)
    srv.settimeout(180)
    try:
        conn, _ = srv.accept()
        conn.recv(4096)
        conn.sendall(b"+PONG\r\n")
        conn.close()
    except (socket.timeout, OSError):
        pass
    finally:
        srv.close()


RACY_SRC = r'''
import "std/threads.nx";
static let total:long long=0;
function worker(index:int):void {
    for i in range(0,200000) {
        total=total+1;
        if i%1000==0 { thread_yield(); }
    }
}
print(parallel_run(4,Worker(worker)));
print(total);
'''

CLEAN_RACE_SRC = r'''
import "std/errgroup.nx";
import "std/sync_go.nx";
let map=SyncMap<long long,long long>.new();
let group=WaitGroup.new();
let tgroup=ThreadErrGroup.new();
for i in range(0,4) {
    group.add(1);
    let index=i;
    let g=group.clone();
    let m=map.clone();
    tgroup.go(closure once [copy index:long long,
            move g:WaitGroup,
            move m:SyncMap<long long,long long>]():long long {
        for j in range(0,2000) {
            m.store(index,j);
            let v=m.load(index);
        }
        g.done();
        return 0;
    });
}
print(tgroup.wait(),group.wait(5000),map.length());
context_clear_current();
'''


def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        shutil.copytree(ROOT / "std", tmp / "std",
                        ignore=shutil.ignore_patterns("*.o"))

        expect_audit(tmp, "context core", CONTEXT_SRC,
                     CONTEXT_OUT)
        expect_audit(tmp, "sync go types", SYNC_SRC, SYNC_OUT)
        expect_audit(tmp, "fiber context + errgroup",
                     FIBER_SRC, FIBER_OUT)
        expect_audit(tmp, "thread errgroup + sync",
                     THREAD_SRC, THREAD_OUT)
        expect(tmp, "web request context", WEB_SRC, WEB_OUT)

        # WaitGroup negative counter panics (Go parity).
        r, exe = build(tmp, r'''
import "std/sync_go.nx";
let group=WaitGroup.new();
group.done();
print("unreachable");
''')
        if r.returncode != 0:
            check("waitgroup negative panics", False,
                  (r.stdout + r.stderr)[:300])
        else:
            q = subprocess.run([str(exe)], capture_output=True,
                               text=True, timeout=30)
            check("waitgroup negative panics",
                  q.returncode == 101
                  and "WaitGroup counter went negative"
                  in q.stderr,
                  f"rc={q.returncode} err={q.stderr[:200]!r}")

        # Item 5 unsafe audit: forged from_state addresses
        # panic (registry-validated, never dereferenced);
        # a live state's raw_state still clones exactly.
        expect(tmp, "context from_state live clone", r'''
import "std/context.nx";
let pair=context_with_cancel(context_background());
let ctx2=Context.from_state(pair.ctx.raw_state());
print(ctx2.is_done());
let did=pair.cancel.cancel();
print(did);
print(ctx2.is_done());
''', "false\ntrue\ntrue\n")
        r, exe = build(tmp, r'''
import "std/context.nx";
let ctx=Context.from_state(12345);
print(ctx.is_done());
''')
        if r.returncode != 0:
            check("context from_state forged panics", False,
                  (r.stdout + r.stderr)[:300])
        else:
            q = subprocess.run([str(exe)], capture_output=True,
                               text=True, timeout=30)
            check("context from_state forged panics",
                  q.returncode == 101
                  and "not a live context" in q.stderr,
                  f"rc={q.returncode} err={q.stderr[:200]!r}")

        # DB/HTTP client ctx forms against loopback fakes.
        http_port = free_port()
        redis_port = free_port()
        hits = []
        http_thread = threading.Thread(
            target=serve_http, args=(http_port, hits),
            daemon=True)
        redis_thread = threading.Thread(
            target=serve_redis, args=(redis_port,),
            daemon=True)
        http_thread.start()
        redis_thread.start()
        expect(tmp, "http/redis client ctx",
               client_src(http_port, redis_port),
               "http cancelled 1004\nhttp deadline 1005\n"
               "http ok true\n200\nredis connect true\n"
               "redis ping true\nredis cancelled 1004\n")
        check("cancelled http never dialed", len(hits) == 2,
              f"hits={len(hits)}")

        # Race tool: clean corpus required clean, racy
        # program must be reported (or labelled unavailable).
        for name, src, want in (
                ("race clean corpus", CLEAN_RACE_SRC, 0),
                ("race detects shared static", RACY_SRC, 1)):
            prog = tmp / "race.nx"
            prog.write_text(src)
            q = subprocess.run(
                ["python3", str(ROOT / "tools"
                                / "race_report.py"),
                 str(prog)],
                capture_output=True, text=True, timeout=300,
                cwd=ROOT)
            if q.returncode == 2:
                skip(name, q.stdout.strip()[:160])
            else:
                check(name, q.returncode == want,
                      f"rc={q.returncode} "
                      f"out={q.stdout[:300]!r}")

    for s in skipped:
        print("SKIP", s)
    for f in failures:
        print("FAIL", f)
    if failures:
        print(f"context_concurrency: {len(failures)} "
              f"failures of {checks} checks "
              f"({len(skipped)} skipped)")
        return 1
    print(f"context_concurrency: {checks} checks passed "
          f"({len(skipped)} skipped)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
