#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Single-process web mode regression fixtures (0.116).

workers=0 is the explicit Rust-model option: serve in the
current process, no supervisor spawn, no worker recycle
(max_requests_per_worker is ignored in this mode), graceful
SIGINT/SIGTERM shutdown still drains in-process. The tradeoff
is pinned here too: a handler panic kills the whole process
(exit 101, no restart), unlike workers>=1 where the supervisor
restarts the worker. workers=1 with recycle and workers>=2
keep the supervised model unchanged. Negative workers is
rejected (serve returns -22/EINVAL) instead of being clamped
into a mode the operator did not ask for.
"""
import http.client
import os
import subprocess
import sys
import tempfile
import time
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
        failures.append(name)
        print(f"FAIL {name}: {detail}")


def skip(name, why):
    skips.append(name)
    print(f"SKIP {name} ({why})")


SERVER = r'''
import "std:web/web";
class App extends WebApp {
    public constructor() {super();}
    public override function handle_route(ctx:WebContext):WebContext {
        if ctx.route_id==1 {
            ctx.text(200,"ok");
            return move ctx;
        }
        if ctx.route_id==2 {
            let pid=os_getpid();
            ctx.text(200,f"{pid}");
            return move ctx;
        }
        if ctx.route_id==3 {
            let zero:long long=0;
            let boom=1/zero;
            ctx.text(200,"never");
            return move ctx;
        }
        ctx.json_error(404,"not found");
        return move ctx;
    }
}
let app=App();
app.get("/health",1);
app.get("/pid",2);
app.get("/boom",3);
app.log_requests=false;
let config=WebServerConfig();
let parsed=pyi_parse_i64(arg(1));
config.port=parsed.unwrap();
let parsed2=pyi_parse_i64(arg(2));
config.workers=parsed2.unwrap();
let parsed3=pyi_parse_i64(arg(3));
config.max_requests_per_worker=parsed3.unwrap();
config.reuseport=config.workers>1;
let code:long long=0;
if web_is_worker() {
    code=web_serve_worker<App>(move app,move config);
}else {
    code=web_serve_supervised<App>(move app,move config);
}
set_exit_code((int)code);
'''


def free_port():
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def children(pid):
    """Direct child pids via /proc, or None when unavailable."""
    if not Path("/proc").is_dir():
        return None
    found = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            stat = (entry / "stat").read_text()
        except OSError:
            continue
        # comm may contain spaces/parens; ppid follows the last ')'
        tail = stat.rsplit(")", 1)[-1].split()
        if len(tail) >= 2 and tail[1] == str(pid):
            found.append(int(entry.name))
    return found


def get(port, path):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        conn.request("GET", path)
        resp = conn.getresponse()
        return resp.status, resp.read()
    finally:
        conn.close()


def wait_up(proc, port, timeout=15):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            return False
        try:
            status, _ = get(port, "/health")
            if status == 200:
                return True
        except OSError:
            pass
        time.sleep(0.1)
    return False


def start(exe, workers, max_requests):
    port = free_port()
    proc = subprocess.Popen(
        [str(exe), str(port), str(workers), str(max_requests)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    return proc, port


def stop(proc):
    if proc.poll() is None:
        proc.terminate()
    try:
        out, _ = proc.communicate(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill()
        out, _ = proc.communicate(timeout=10)
    return proc.returncode, out or ""


def main():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        src = ROOT / ".web-single-server.nx"
        src.write_text(SERVER)
        exe = tmp / "web_single_server"
        try:
            r = subprocess.run(
                [FRONTEND, "build", str(src), "--strict-threads",
                 "-O2", "-o", str(exe)],
                capture_output=True, text=True, timeout=300, cwd=ROOT)
        finally:
            src.unlink(missing_ok=True)
        check("web_single build", r.returncode == 0,
              (r.stdout + r.stderr)[:800])
        if r.returncode != 0:
            return finish()

        # workers=0 with a tiny recycle limit: recycle must be
        # ignored, no child may ever appear, pid is our own.
        proc, port = start(exe, 0, 3)
        try:
            check("workers=0 up", wait_up(proc, port))
            kids = children(proc.pid)
            if kids is None:
                skip("workers=0 no children", "no /proc")
            else:
                check("workers=0 no children", kids == [], str(kids))
            status, body = get(port, "/pid")
            check("workers=0 serves in-process",
                  status == 200 and int(body) == proc.pid,
                  f"{status} pid={body!r} proc={proc.pid}")
            ok = True
            for _ in range(12):
                status, body = get(port, "/health")
                ok = ok and status == 200 and body == b"ok"
            check("workers=0 recycle ignored past limit", ok)
            status, body = get(port, "/pid")
            check("workers=0 same pid after limit",
                  status == 200 and int(body) == proc.pid,
                  f"{status} pid={body!r} proc={proc.pid}")
            kids = children(proc.pid)
            if kids is not None:
                check("workers=0 still no children", kids == [],
                      str(kids))
        finally:
            rc, out = stop(proc)
        check("workers=0 graceful shutdown rc 0", rc == 0, str(rc))
        check("workers=0 mode announced",
              "single-process" in out, out[-300:])

        # workers=0 panic: whole process dies 101, no restart.
        proc, port = start(exe, 0, 0)
        try:
            check("workers=0 panic instance up", wait_up(proc, port))
            try:
                get(port, "/boom")
            except OSError:
                pass
            rc, out = stop(proc)
            check("workers=0 panic exits 101", rc == 101, str(rc))
            check("workers=0 panic named", "panic" in out, out[-300:])
            try:
                get(port, "/health")
                alive = True
            except OSError:
                alive = False
            check("workers=0 panic not restarted", not alive)
        finally:
            if proc.poll() is None:
                stop(proc)

        # Negative workers: rejected, exits promptly nonzero.
        proc, port = start(exe, -1, 0)
        try:
            deadline = time.time() + 10
            while proc.poll() is None and time.time() < deadline:
                time.sleep(0.1)
            check("workers=-1 exits promptly",
                  proc.poll() is not None)
            rc, out = stop(proc)
            check("workers=-1 rejected nonzero", rc != 0, str(rc))
        finally:
            if proc.poll() is None:
                stop(proc)

        # workers=2 unchanged: supervisor + 2 children, panic
        # isolation with restart, graceful shutdown rc 0.
        proc, port = start(exe, 2, 20000)
        try:
            check("workers=2 up", wait_up(proc, port))
            kids = children(proc.pid)
            if kids is None:
                skip("workers=2 children", "no /proc")
            else:
                check("workers=2 spawns 2 children",
                      len(kids) == 2, str(kids))
            status, body = get(port, "/pid")
            check("workers=2 serves from worker",
                  status == 200 and int(body) != proc.pid,
                  f"{status} pid={body!r} proc={proc.pid}")
            try:
                get(port, "/boom")
            except OSError:
                pass
            time.sleep(0.8)
            status, _ = get(port, "/health")
            check("workers=2 panic isolation restart",
                  status == 200, str(status))
        finally:
            rc, out = stop(proc)
        check("workers=2 graceful shutdown rc 0", rc == 0, str(rc))
        check("workers=2 panic restart message",
              "web worker panicked (exit 101" in out, out[-300:])

        # workers=1 with recycle unchanged: supervised, 1 child.
        proc, port = start(exe, 1, 4)
        try:
            check("workers=1 recycle up", wait_up(proc, port))
            kids = children(proc.pid)
            if kids is None:
                skip("workers=1 recycle child", "no /proc")
            else:
                check("workers=1 recycle supervised 1 child",
                      len(kids) == 1, str(kids))
            status, body = get(port, "/pid")
            check("workers=1 recycle serves from worker",
                  status == 200 and int(body) != proc.pid,
                  f"{status} pid={body!r} proc={proc.pid}")
            ok = True
            for _ in range(12):
                status, _ = get(port, "/health")
                ok = ok and status == 200
            check("workers=1 recycle keeps serving", ok)
        finally:
            rc, out = stop(proc)
        check("workers=1 graceful shutdown rc 0", rc == 0, str(rc))
    return finish()


def finish():
    print(f"web_single: {checks - len(failures)} PASS, "
          f"{len(failures)} FAIL, {len(skips)} skipped")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
