#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Full profiler (0.110): CPU sampling with symbolised stacks,
heap allocation sites with in-use tracking, block/mutex
contention, fiber dump, folded + flamegraph export, pprof
protobuf (verified with `go tool pprof` when Go is present,
explicit SKIP otherwise), /debug/pprof endpoints, env
autostart + `nx profile` CLI, profiler-off overhead.

Linux loopback only for the endpoint section.
"""
import gzip
import http.client
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = str(ROOT / "nxc-self")
checks = 0
failures = []
skips = []


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}: {detail}")
        print(f"FAIL {name}: {detail}")


def skip(name, why):
    skips.append(name)
    print(f"SKIP {name} ({why})")


def build(tmp, name, src, extra=(), debug=False):
    # Entry lives in ROOT so std: imports resolve (the
    # http_depth pattern); the binary goes to tmp.
    entry = ROOT / f".profile-{name}.nx"
    entry.write_text(src)
    exe = tmp / name
    if exe.exists():
        exe.unlink()
    env = dict(os.environ)
    local = str(Path.home() / "workspace/llvm-local/root/usr/lib"
                "/x86_64-linux-gnu")
    env["LIBRARY_PATH"] = local + ":" + env.get("LIBRARY_PATH", "")
    # debug=-g: profile symbolisation reads the ELF .symtab
    # (PROFILE.md: internal functions name correctly in
    # unstripped binaries; a stripped default build degrades
    # to dladdr/hex, labelled). Only the fixture's name checks
    # need it; the web app builds default (stripped).
    r = subprocess.run(
        [FRONTEND, "build", str(entry), "-O2",
         *(("-g",) if debug else ()), *extra,
         "-o", str(exe)],
        capture_output=True, text=True, timeout=300, cwd=ROOT,
        env=env)
    entry.unlink(missing_ok=True)
    check(f"{name} build", r.returncode == 0,
          (r.stdout + r.stderr)[-800:])
    return exe if r.returncode == 0 else None


def run(exe, *args, timeout=60, env=None):
    return subprocess.run([str(exe), *args], capture_output=True,
                          text=True, timeout=timeout, env=env)


FIXTURE = r'''
import "std:profile";
import "std:sync";
import "std:async";
import "std:thread_job";
import "std:nx/time";

function hot_spin(n:long long):long long {
    // Recursive split: -O2 cannot inline the hot frame away.
    if n>2000000 {
        return hot_spin(n/2)+hot_spin(n-n/2);
    }
    let acc:long long=0;
    for i in range(0,n) {
        acc=acc+(i*i)%97;
        if acc>1000000000 {acc=acc/2;}
    }
    return acc;
}
function warm_caller(n:long long):long long {
    if n>4000000 {
        return warm_caller(n/2)+warm_caller(n-n/2);
    }
    return hot_spin(n);
}
function make_item(n:long long):String {
    // Recursive: allocation site survives -O2 inlining.
    if n>0 {
        let item=make_item(n-1);
        item.append_byte(120);
        return move item;
    }
    return String();
}
function alloc_hot(count:long long):Vector<String> {
    let kept=Vector<String>();
    for i in range(0,count) {
        kept.push(make_item(64));
    }
    return move kept;
}
let mode=arg(1);
if mode=="cpu" {
    print("start",profile_cpu_start(200));
    print("again",profile_cpu_start(200));
    let sink=warm_caller(120000000);
    print("sink",sink>0);
    let text=profile_cpu_stop();
    print("samples",profile_cpu_samples());
    print("text-hot",text.contains("hot_spin"));
    let folded=profile_cpu_folded();
    print("folded-hot",folded.contains("hot_spin"));
    print("folded-caller",folded.contains("warm_caller"));
    let proto=profile_cpu_proto();
    print("proto-gzip",proto.length()>2
          && proto.byte_at(0)==31 && proto.byte_at(1)==139);
    print("write-proto",profile_write(arg(2),move proto));
    print("write-folded",profile_write(arg(3),folded.clone()));
    let svg=profile_flame_svg(folded.clone(),"cpu test");
    print("svg",svg.contains("<svg")
          && svg.contains("hot_spin"));
    print("write-svg",profile_write(arg(4),move svg));
    let html=profile_flame_html(move folded,"cpu test");
    print("html",html.contains("<table>")
          && html.contains("hot_spin"));
    let stop_again=profile_cpu_stop();
    print("stop-again",stop_again.length());
}
if mode=="heap" {
    print("start",profile_heap_start(1));
    print("again",profile_heap_start(1));
    let before=profile_alloc_count();
    let kept=alloc_hot(2000);
    let during=profile_heap_text();
    print("heap-site",during.contains("make_item"));
    print("kept",kept.length());
    print("alloc-delta",profile_alloc_count()-before>=2000);
    print("write-proto",
          profile_write(arg(2),profile_heap_proto()));
    print("write-folded",
          profile_write(arg(3),profile_heap_folded()));
    print("during-begin");
    print(during.to_string());
    print("during-end");
    drop(kept);
    let after=profile_heap_text();
    print("after-begin");
    print(after.to_string());
    print("after-end");
    let heap_stopped=profile_heap_stop();
    print("stop",heap_stopped.length()>0);
    print("enabled",profile_heap_enabled());
}
if mode=="block" {
    print("start",profile_block_start(1000));
    let mutex=Mutex<long long>.new(1);
    let other=mutex.clone();
    print("lock",mutex.lock());
    let job=spawn_thread_job(
        closure once [move other:Mutex<long long>]():long long {
            let r=other.lock();
            let value=other.get();
            let u=other.unlock();
            return value+(long long)r+(long long)u;
        });
    print("spawned",job.is_ok());
    let _slept=time_sleep(0.15);
    print("unlock",mutex.unlock());
    if job.is_ok() {
        let handle=job.take();
        print("join",handle.join(5000),handle.result());
    }
    let rw=RwLock<long long>.new(5);
    rw.write_lock();
    let rw_other=rw.clone();
    let rw_job=spawn_thread_job(
        closure once [move rw_other:RwLock<long long>]():long long {
            rw_other.read_lock();
            let value=rw_other.get();
            rw_other.read_unlock();
            return value;
        });
    let _slept2=time_sleep(0.12);
    rw.write_unlock();
    if rw_job.is_ok() {
        let handle=rw_job.take();
        print("rw-join",handle.join(5000),handle.result());
    }
    let text=profile_block_text();
    print("block-mutex",text.contains("mutex "));
    print("block-rwlock",text.contains("rwlock-read"));
    let mutex_text=profile_mutex_text();
    print("mutex-only",mutex_text.contains("mutex profile")
          && !mutex_text.contains("chan-"));
    print("write-proto",
          profile_write(arg(2),profile_block_proto()));
    print("write-folded",
          profile_write(arg(3),profile_block_folded()));
    let block_stopped=profile_block_stop();
    print("stop",block_stopped.length()>0);
}
if mode=="fiber" {
    print("block-start",profile_block_start(0));
    let runtime=AsyncRuntime();
    let ch=AsyncChannel<long long>(0);
    let sleeper=runtime.spawn_named("prof-sleeper",
        closure once ():void {
            let rc=async_sleep_ms(400);
            print("sleeper-done",rc);
        });
    let waiter=runtime.spawn_named("prof-waiter",
        closure once [copy ch:AsyncChannel<long long>]():void {
            let got=ch.recv();
            print("waiter-got",got.is_ok());
        });
    let dumper=runtime.spawn_named("prof-dumper",
        closure once [copy ch:AsyncChannel<long long>]():void {
            let rc=async_sleep_ms(80);
            let dump=profile_fibers();
            print("dump-sleeper",dump.contains("prof-sleeper"));
            print("dump-waiter",dump.contains("prof-waiter"));
            print("dump-parked",dump.contains("parked"));
            print("dump-chan",dump.contains("chan-recv"));
            let folded=profile_fibers_folded();
            print("folded-waiter",
                  folded.contains("prof-waiter"));
            let sent=ch.send(7);
            print("sent",sent);
        });
    print("run",runtime.run());
    let block=profile_block_text();
    print("block-chan",block.contains("chan-recv"));
    let threads=profile_threads();
    print("threads",threads.length()>0);
    let stats=profile_stats();
    print("stats",stats.contains("rss_bytes="));
}
if mode=="bench" {
    let kind=arg(2);
    if kind=="cpu" {print(profile_cpu_start(100));}
    if kind=="heap" {print(profile_heap_start(1));}
    if kind=="block" {print(profile_block_start(1000));}
    let started=time_monotonic_ns();
    let acc:long long=0;
    for round in range(0,30) {
        let kept=alloc_hot(200);
        acc=acc+kept.length();
        drop(kept);
        acc=acc+hot_spin(2000000);
    }
    let elapsed=time_monotonic_ns()-started;
    print("elapsed",elapsed);
    print("acc",acc>0);
    if kind=="cpu" {let t=profile_cpu_stop();
                    print("samples",profile_cpu_samples());}
    if kind=="heap" {let t=profile_heap_stop();
                     print("heap",t.length()>0);}
    if kind=="block" {let t=profile_block_stop();
                      print("block",t.length()>0);}
}
if mode=="envwork" {
    let sink=warm_caller(60000000);
    let kept=alloc_hot(500);
    print("envwork",sink>0,kept.length());
}
'''

WEB_APP = r'''
import "std:web/http_depth";
class App extends WebApp {
    public constructor() {super();}
    public override function handle_route(ctx:WebContext):WebContext {
        if ctx.route_id==1 {
            let total:long long=0;
            for i in range(0,40000000) {total=total+i%7;}
            let text=pyi_i64_text(total);
            ctx.text(200,text.to_string());
            return move ctx;
        }
        if ctx.route_id==2 {
            let kept=Vector<String>();
            for i in range(0,500) {
                let item=String();
                for k in range(0,64) {item.append_byte(121);}
                kept.push(move item);
            }
            ctx.text(200,"allocated");
            return move ctx;
        }
        ctx.json_error(404,"not found");
        return move ctx;
    }
}
let parsed=pyi_parse_i64(arg(1));
let config=WebServerConfig();
config.port=parsed.unwrap();
let app=App();
app.get("/burn",1);
app.get("/alloc",2);
app.pprof_enabled=true;
if web_is_worker() {
    print(web_serve_worker<App>(move app,move config));
}else {
    print(web_serve_supervised<App>(move app,move config));
}
'''


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def http_get(port, path):
    conn = http.client.HTTPConnection("127.0.0.1", port,
                                      timeout=15)
    conn.request("GET", path)
    response = conn.getresponse()
    body = response.read()
    headers = {k.lower(): v for k, v in response.getheaders()}
    conn.close()
    return response.status, headers, body


def go_pprof_top(path):
    go = shutil.which("go")
    if not go:
        candidate = (Path.home() / "workspace/go-local/root/usr"
                     "/lib/go-1.22/bin/go")
        if candidate.is_file():
            go = str(candidate)
    if not go:
        return None
    env = dict(os.environ)
    env["GOCACHE"] = str(Path(tempfile.gettempdir())
                         / "nix-profile-gocache")
    return subprocess.run(
        [go, "tool", "pprof", "-top", str(path)],
        capture_output=True, text=True, timeout=120, env=env)


def main():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        exe = build(tmp, "proftest", FIXTURE, debug=True)
        if exe is None:
            print(f"{checks} profile checks, "
                  f"{len(failures)} failures")
            return 1

        proto = tmp / "cpu.pprof"
        folded = tmp / "cpu.folded"
        svg = tmp / "flame.svg"
        q = run(exe, "cpu", str(proto), str(folded), str(svg))
        out = q.stdout
        check("cpu rc", q.returncode == 0, q.stderr[-400:])
        check("cpu start", "start 0" in out, out)
        check("cpu double start busy", "again -16" in out, out)
        m = re.search(r"samples (\d+)", out)
        check("cpu samples", bool(m) and int(m.group(1)) > 10,
              out)
        for needle in ("text-hot true", "folded-hot true",
                       "folded-caller true", "proto-gzip true",
                       "svg true", "html true",
                       "stop-again 0"):
            check(f"cpu {needle}", needle in out, out)
        check("cpu folded file",
              folded.is_file()
              and "hot_spin" in folded.read_text())
        try:
            ET.parse(svg)
            check("flame svg xml", True)
        except Exception as exc:  # noqa: BLE001
            check("flame svg xml", False, str(exc))
        raw = gzip.decompress(proto.read_bytes())
        check("cpu proto strings", b"hot_spin" in raw
              and b"samples" in raw)
        r = go_pprof_top(proto)
        if r is None:
            skip("go tool pprof cpu", "go not installed")
        else:
            check("go tool pprof cpu",
                  r.returncode == 0 and "hot_spin" in r.stdout,
                  (r.stdout + r.stderr)[-400:])

        heap_proto = tmp / "heap.pprof"
        heap_folded = tmp / "heap.folded"
        q = run(exe, "heap", str(heap_proto), str(heap_folded))
        out = q.stdout
        check("heap rc", q.returncode == 0, q.stderr[-400:])
        for needle in ("start 0", "again -16", "heap-site true",
                       "kept 2000", "alloc-delta true",
                       "stop true", "enabled false"):
            check(f"heap {needle}", needle in out, out)

        def inuse(section):
            # In-use bytes of the make_item site row (4th
            # column); totals include dump/print arenas.
            body = out.split(section + "-begin", 1)[1] \
                .split(section + "-end", 1)[0]
            for line in body.splitlines():
                if "make_item" in line:
                    parts = line.split()
                    if len(parts) >= 4 and parts[0].isdigit():
                        return int(parts[3])
            return -1

        check("heap inuse shrinks after drop",
              inuse("during") > 100000
              and 0 <= inuse("after") < inuse("during"),
              f"during={inuse('during')} after={inuse('after')}")
        check("heap folded site",
              "make_item" in heap_folded.read_text())
        r = go_pprof_top(heap_proto)
        if r is None:
            skip("go tool pprof heap", "go not installed")
        else:
            check("go tool pprof heap",
                  r.returncode == 0
                  and "make_item" in r.stdout,
                  (r.stdout + r.stderr)[-400:])

        block_proto = tmp / "block.pprof"
        block_folded = tmp / "block.folded"
        q = run(exe, "block", str(block_proto),
                str(block_folded))
        out = q.stdout
        check("block rc", q.returncode == 0, q.stderr[-400:])
        for needle in ("start 0", "spawned true", "join 0 1",
                       "rw-join 0 5", "block-mutex true",
                       "block-rwlock true", "mutex-only true",
                       "stop true"):
            check(f"block {needle}", needle in out, out)
        r = go_pprof_top(block_proto)
        if r is None:
            skip("go tool pprof block", "go not installed")
        else:
            check("go tool pprof block", r.returncode == 0,
                  (r.stdout + r.stderr)[-400:])

        q = run(exe, "fiber")
        out = q.stdout
        check("fiber rc", q.returncode == 0, q.stderr[-400:])
        for needle in ("dump-sleeper true", "dump-waiter true",
                       "dump-parked true", "dump-chan true",
                       "folded-waiter true", "block-chan true",
                       "threads true", "stats true", "run 0"):
            check(f"fiber {needle}", needle in out, out)

        out_dir = tmp / "env-out"
        out_dir.mkdir()
        env = dict(os.environ)
        env["NIX_PROFILE"] = "cpu,heap,block"
        env["NIX_PROFILE_DIR"] = str(out_dir)
        q = run(exe, "envwork", env=env)
        check("env rc", q.returncode == 0, q.stderr[-400:])
        for name in ("cpu.txt", "cpu.folded", "cpu.pprof",
                     "heap.txt", "heap.pprof", "block.txt",
                     "mutex.txt", "fibers.txt"):
            check(f"env file {name}",
                  (out_dir / name).is_file()
                  and (out_dir / name).stat().st_size > 0)
        check("env cpu folded hot",
              "hot_spin" in (out_dir / "cpu.folded").read_text())
        cli_out = tmp / "cli-out"
        r = subprocess.run(
            [sys.executable, str(ROOT / "nx"), "profile", "run",
             "--out", str(cli_out), "--", str(exe), "envwork"],
            capture_output=True, text=True, timeout=120,
            cwd=ROOT)
        check("nx profile run", r.returncode == 0
              and (cli_out / "flame.svg").is_file()
              and "hot_spin" in r.stdout,
              (r.stdout + r.stderr)[-400:])
        r = subprocess.run(
            [sys.executable, str(ROOT / "nx"), "profile", "top",
             str(proto)],
            capture_output=True, text=True, timeout=60,
            cwd=ROOT)
        check("nx profile top proto", r.returncode == 0
              and "hot_spin" in r.stdout,
              (r.stdout + r.stderr)[-300:])
        cli_svg = tmp / "cli.svg"
        cli_html = tmp / "cli.html"
        r = subprocess.run(
            [sys.executable, str(ROOT / "nx"), "profile",
             "flame", str(folded), "-o", str(cli_svg),
             "--html", str(cli_html), "--title", "cli test"],
            capture_output=True, text=True, timeout=60,
            cwd=ROOT)
        check("nx profile flame", r.returncode == 0
              and "hot_spin" in cli_svg.read_text()
              and "hot_spin" in cli_html.read_text(),
              (r.stdout + r.stderr)[-300:])

        times = {}
        for kind in ("off", "cpu", "heap", "block"):
            best = None
            for _ in range(3):
                q = run(exe, "bench", kind)
                m = re.search(r"elapsed (\d+)", q.stdout)
                if m:
                    value = int(m.group(1))
                    best = value if best is None else min(
                        best, value)
            times[kind] = best
        print("profile overhead ns:", times)
        check("overhead measured",
              all(times[k] for k in times), str(times))
        if all(times[k] for k in times):
            check("cpu overhead bounded",
                  times["cpu"] < times["off"] * 3,
                  str(times))
            check("block overhead bounded",
                  times["block"] < times["off"] * 3,
                  str(times))

        web = build(tmp, "profweb", WEB_APP)
        if web is not None:
            port = free_port()
            proc = subprocess.Popen(
                [str(web), str(port)], stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True)
            try:
                deadline = time.time() + 15
                up = False
                while time.time() < deadline:
                    try:
                        with socket.create_connection(
                                ("127.0.0.1", port), 0.5):
                            up = True
                            break
                    except OSError:
                        time.sleep(0.05)
                check("web up", up)
                status, _, body = http_get(port, "/debug/pprof/")
                check("endpoint index", status == 200
                      and b"flamegraph" in body
                      and b"block" in body
                      and b"mutex" in body)
                status, _, body = http_get(
                    port, "/debug/pprof/goroutine")
                check("endpoint goroutine", status == 200
                      and b"fibers:" in body)
                status, _, body = http_get(
                    port, "/debug/pprof/goroutine?format=folded")
                check("endpoint goroutine folded",
                      status == 200 and b"thread;" in body,
                      body[:200])
                status, _, body = http_get(
                    port, "/debug/pprof/heap/start?rate=1")
                check("endpoint heap start", status == 200,
                      body[:200])
                http_get(port, "/alloc")
                status, _, body = http_get(
                    port, "/debug/pprof/heap")
                check("endpoint heap", status == 200
                      and b"heap profile:" in body
                      and b"rss_bytes=" in body
                      and b"web_dispatched=" in body,
                      body[:300])
                status, headers, body = http_get(
                    port, "/debug/pprof/heap?format=proto")
                check("endpoint heap proto", status == 200
                      and body[:2] == b"\x1f\x8b")
                status, _, body = http_get(
                    port, "/debug/pprof/allocs")
                check("endpoint allocs", status == 200
                      and b"alloc_objects=" in body)
                status, _, body = http_get(
                    port, "/debug/pprof/heap/stop")
                check("endpoint heap stop", status == 200)
                status, _, body = http_get(
                    port, "/debug/pprof/block/start?min_ns=0")
                check("endpoint block start", status == 200)
                status, _, body = http_get(
                    port, "/debug/pprof/block")
                check("endpoint block", status == 200
                      and b"block profile:" in body)
                status, _, body = http_get(
                    port, "/debug/pprof/mutex")
                check("endpoint mutex", status == 200
                      and b"mutex profile:" in body)
                status, _, body = http_get(
                    port, "/debug/pprof/block/stop")
                check("endpoint block stop", status == 200)
                status, _, body = http_get(
                    port, "/debug/pprof/profile/start")
                check("endpoint cpu start", status == 200)
                http_get(port, "/burn")
                status, _, body = http_get(
                    port, "/debug/pprof/profile/stop")
                check("endpoint cpu stop", status == 200
                      and b"cpu profile:" in body
                      and b"cpu profile: 0 samples" not in body,
                      body[:300])
                status, headers, body = http_get(
                    port,
                    "/debug/pprof/profile?seconds=1"
                    "&format=proto")
                check("endpoint cpu proto", status == 200
                      and body[:2] == b"\x1f\x8b")
                status, headers, body = http_get(
                    port, "/debug/pprof/flamegraph")
                check("endpoint flamegraph", status == 200
                      and b"<svg" in body, body[:200])
                status, _, body = http_get(
                    port, "/debug/pprof/symbol?pc=0")
                check("endpoint symbol", status == 200)
                status, _, _ = http_get(
                    port, "/debug/pprof/nope")
                check("endpoint unknown 404", status == 404)
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=10)

    print(f"{checks} profile checks passed"
          if not failures else
          f"{checks} profile checks, {len(failures)} failures")
    if skips:
        print(f"{len(skips)} skipped ({', '.join(skips)})")
    for failure in failures:
        print("FAIL", failure)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
